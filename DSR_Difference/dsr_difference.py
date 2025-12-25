import json
import statistics as stats
import sys
from pathlib import Path


class DsrDifference:
    def __init__(self, base_dir_1, base_dir_2, result_dir=None):
        self.base_dir_1 = Path(base_dir_1)
        self.base_dir_2 = Path(base_dir_2)
        self.result_dir = (
            Path(result_dir)
            if result_dir is not None
            else (self.base_dir_1.parent / "Results")
        )
        self.result_dir.mkdir(parents=True, exist_ok=True)

        self.data1 = self._load_run(self.base_dir_1)
        self.data2 = self._load_run(self.base_dir_2)

        self.diff = self._compute_diff(self.data1, self.data2)
        self._save_result()

    def _load_run(self, base_dir):
        raw_dir = base_dir / "Raw_Data"

        pm_files = sorted(raw_dir.glob("presentmon_summary_*.json"))
        if not pm_files:
            print(f"[DSR] No presentmon_summary_*.json in {raw_dir}, aborting.")
            sys.exit(1)
        pm_path = pm_files[0]

        if not (raw_dir / "quality_status.json").exists():
            print(f"[DSR] quality_status.json not found in {raw_dir}, aborting.")
            sys.exit(1)

        if not (raw_dir / "system_status.json").exists():
            print(f"[DSR] system_status.json not found in {raw_dir}, aborting.")
            sys.exit(1)

        with pm_path.open("r", encoding="utf-8") as f:
            pm = json.load(f)

        qs_path = raw_dir / "quality_status.json"
        with qs_path.open("r", encoding="utf-8") as f:
            qs = json.load(f)

        ss_path = raw_dir / "system_status.json"
        with ss_path.open("r", encoding="utf-8") as f:
            ss = json.load(f)

        return {
            "presentmon": pm,
            "quality": qs,
            "system": ss,
        }

    def _presentmon_metrics(self, pm):
        samples = pm.get("samples", [])
        if not samples:
            return {}

        def mean(field):
            vals = [
                s[field]
                for s in samples
                if field in s and isinstance(s[field], (int, float))
            ]
            return stats.mean(vals) if vals else None

        frame_times = [
            s.get("FrameTime")
            for s in samples
            if isinstance(s.get("FrameTime"), (int, float))
        ]
        fps_mean = 1000.0 / (stats.mean(frame_times) if frame_times else 1.0)

        return {
            "fps_mean": fps_mean,
            "frame_time_mean": mean("FrameTime"),
            "gpu_busy_mean": mean("GPUBusy"),
            "gpu_time_mean": mean("GPUTime"),
            "cpu_busy_mean": mean("CPUBusy"),
        }

    def _quality_metrics(self, qs):
        per_second = qs.get("per_second", [])
        if not per_second:
            return {}

        fields_map = {
            "laplacianvariance": "laplacian_variance",
            "tenengradrms": "tenengrad_rms",
            "colorfulnesshs": "colorfulness_hs",
            "saturationmean": "saturation_mean",
            "lumamean": "luma_mean",
            "lumarmscontrast": "luma_rms_contrast",
            "bandingratio": "banding_ratio",
        }

        agg = {k: [] for k in fields_map.keys()}

        for entry in per_second:
            q = entry.get("quality", {})
            for out_key, src_key in fields_map.items():
                v = q.get(src_key)
                if isinstance(v, (int, float)):
                    agg[out_key].append(v)

        def mean_or_none(vals):
            return stats.mean(vals) if vals else None

        return {k: mean_or_none(vs) for k, vs in agg.items()}

    def _system_metrics(self, ss):
        per_second = ss.get("per_second", [])
        if not per_second:
            return {}

        cpu_total_vals = []
        cpu_power_vals = []
        gpu_power_vals = []
        gpu_mem_vals = []

        for entry in per_second:
            sensors = entry.get("sensors", {})
            cpu = sensors.get("cpu", {})
            gpu = sensors.get("gpu", {})

            cpu_total = cpu.get("CPU Total", {})
            if isinstance(cpu_total, dict) and isinstance(
                cpu_total.get("Value"), (int, float)
            ):
                cpu_total_vals.append(cpu_total["Value"])

            package = cpu.get("Package", {})
            if (
                isinstance(package, dict)
                and package.get("Type") == "Power"
                and isinstance(package.get("Value"), (int, float))
            ):
                cpu_power_vals.append(package["Value"])

            if isinstance(gpu, dict):
                for name, v in gpu.items():
                    if not isinstance(v, dict):
                        continue
                    t = v.get("Type")
                    val = v.get("Value")
                    if not isinstance(val, (int, float)):
                        continue
                    name_l = name.lower()
                    if t == "Power" or "power" in name_l:
                        gpu_power_vals.append(val)
                    if t in ("SmallData", "Data") and any(
                        k in name_l for k in ["memory used", "mem used", "memory usage"]
                    ):
                        gpu_mem_vals.append(val)

        def mean_or_none(vals):
            return stats.mean(vals) if vals else None

        return {
            "cpu_total_load_mean": mean_or_none(cpu_total_vals),
            "cpu_package_power_mean": mean_or_none(cpu_power_vals),
            "gpu_power_mean": mean_or_none(gpu_power_vals),
            "gpu_mem_used_mean": mean_or_none(gpu_mem_vals),
        }

    def _compute_summary(self, data):
        return {
            "presentmon": self._presentmon_metrics(data["presentmon"]),
            "quality": self._quality_metrics(data["quality"]),
            "system": self._system_metrics(data["system"]),
        }

    def _compute_diff(self, d1, d2):
        s1 = self._compute_summary(d1)
        s2 = self._compute_summary(d2)

        def diff_dict(m1, m2):
            keys = set(m1.keys()) | set(m2.keys())
            out = {}
            for k in keys:
                v1 = m1.get(k)
                v2 = m2.get(k)
                if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
                    out[k] = {
                        "v1": v1,
                        "v2": v2,
                        "diff": v2 - v1,
                        "ratio": (v2 / v1) if v1 not in (0, None) else None,
                    }
                else:
                    out[k] = {"v1": v1, "v2": v2, "diff": None, "ratio": None}
            return out

        return {
            "presentmon": diff_dict(s1["presentmon"], s2["presentmon"]),
            "quality": diff_dict(s1["quality"], s2["quality"]),
            "system": diff_dict(s1["system"], s2["system"]),
        }

    def _save_result(self):
        result = {
            "base_dir_1": str(self.base_dir_1),
            "base_dir_2": str(self.base_dir_2),
            "diff": self.diff,
        }

        out_path = self.result_dir / "dsr_diff_result.json"
        with out_path.open("w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
