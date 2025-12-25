import json
import os
import re as regex
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import List, Any, Optional, Tuple, Dict
from Source_Codes.Analyzer.optimizer import Optimizer


class Analyzer(Optimizer):
    def __init__(self):
        super().__init__()
        self.__diff_ratio = 0
        self.__initialize_source()
        self.__initialize_target()
        self.__timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    def __initialize_target(self):
        self.__target_baseline_fhd_dir_path = 'Results/Analyzer/Target_GPU/Baseline/FHD'
        self.__target_baseline_hd_dir_path = 'Results/Analyzer/Target_GPU/Baseline/HD'
        self.__target_baseline_hd_plus_dir_path = 'Results/Analyzer/Target_GPU/Baseline/HD_Plus'
        self.__target_baseline_qhd_dir_path = 'Results/Analyzer/Target_GPU/Baseline/QHD'
        self.__target_baseline_uhd_dir_path = 'Results/Analyzer/Target_GPU/Baseline/UHD'
        self.__target_option_list_path = 'Results/Analyzer/Target_GPU/option_list.txt'

        self.__target_option_list = self.__read_option_list(self.__target_option_list_path)

        self.__target_fhd_option_value_list = self.__read_option_value_files(self.__target_baseline_fhd_dir_path)
        self.__target_hd_option_value_list = self.__read_option_value_files(self.__target_baseline_hd_dir_path)
        self.__target_hd_plus_option_value_list \
            = self.__read_option_value_files(self.__target_baseline_hd_plus_dir_path)
        self.__target_qhd_option_value_list = self.__read_option_value_files(self.__target_baseline_qhd_dir_path)
        self.__target_uhd_option_value_list = self.__read_option_value_files(self.__target_baseline_uhd_dir_path)

        self.__target_fhd_quality_status_list \
            = self.__read_json_list(self.__target_baseline_fhd_dir_path, 'quality_status.json')
        self.__target_hd_quality_status_list \
            = self.__read_json_list(self.__target_baseline_hd_plus_dir_path, 'quality_status.json')
        self.__target_hd_plus_quality_status_list \
            = self.__read_json_list(self.__target_baseline_hd_plus_dir_path, 'quality_status.json')
        self.__target_qhd_quality_status_list \
            = self.__read_json_list(self.__target_baseline_qhd_dir_path, 'quality_status.json')
        self.__target_uhd_quality_status_list \
            = self.__read_json_list(self.__target_baseline_uhd_dir_path, 'quality_status.json')

        self.__target_fhd_system_status_list \
            = self.__read_json_list(self.__target_baseline_fhd_dir_path, 'system_status.json')
        self.__target_hd_system_status_list \
            = self.__read_json_list(self.__target_baseline_hd_dir_path, 'system_status.json')
        self.__target_hd_plus_system_status_list \
            = self.__read_json_list(self.__target_baseline_hd_plus_dir_path, 'system_status.json')
        self.__target_qhd_system_status_list \
            = self.__read_json_list(self.__target_baseline_qhd_dir_path, 'system_status.json')
        self.__target_uhd_system_status_list \
            = self.__read_json_list(self.__target_baseline_uhd_dir_path, 'system_status.json')

        self.__target_fhd_present_mon_list = self.__read_presentmon_list(self.__target_baseline_fhd_dir_path)
        self.__target_hd_present_mon_list = self.__read_presentmon_list(self.__target_baseline_hd_dir_path)
        self.__target_hd_plus_present_mon_list = self.__read_presentmon_list(self.__target_baseline_hd_plus_dir_path)
        self.__target_qhd_present_mon_list = self.__read_presentmon_list(self.__target_baseline_qhd_dir_path)
        self.__target_uhd_present_mon_list = self.__read_presentmon_list(self.__target_baseline_uhd_dir_path)

    def __initialize_source(self):
        self.__source_option_variation_fhd_dir_path = 'Results/Analyzer/Source_GPU/Option_Variations/FHD'
        self.__source_option_variation_hd_dir_path = 'Results/Analyzer/Source_GPU/Option_Variations/HD'
        self.__source_option_variation_hd_plus_dir_path = 'Results/Analyzer/Source_GPU/Option_Variations/HD_Plus'
        self.__source_option_variation_qhd_dir_path = 'Results/Analyzer/Source_GPU/Option_Variations/QHD'
        self.__source_option_variation_uhd_dir_path = 'Results/Analyzer/Source_GPU/Option_Variations/UHD'
        self.__source_option_list_path = 'Results/Analyzer/Source_GPU/option_list.txt'

        self.__source_option_list = self.__read_option_list(self.__source_option_list_path)

        self.__source_fhd_option_value_list = self.__read_option_value_files(self.__source_option_variation_fhd_dir_path)
        self.__source_hd_option_value_list = self.__read_option_value_files(self.__source_option_variation_hd_dir_path)
        self.__source_hd_plus_option_value_list \
            = self.__read_option_value_files(self.__source_option_variation_hd_plus_dir_path)
        self.__source_qhd_option_value_list = self.__read_option_value_files(self.__source_option_variation_qhd_dir_path)
        self.__source_uhd_option_value_list = self.__read_option_value_files(self.__source_option_variation_uhd_dir_path)

        self.__source_fhd_quality_status_list \
            = self.__read_json_list(self.__source_option_variation_fhd_dir_path, 'quality_status.json')
        self.__source_hd_quality_status_list \
            = self.__read_json_list(self.__source_option_variation_hd_plus_dir_path, 'quality_status.json')
        self.__source_hd_plus_quality_status_list \
            = self.__read_json_list(self.__source_option_variation_hd_plus_dir_path, 'quality_status.json')
        self.__source_qhd_quality_status_list \
            = self.__read_json_list(self.__source_option_variation_qhd_dir_path, 'quality_status.json')
        self.__source_uhd_quality_status_list \
            = self.__read_json_list(self.__source_option_variation_uhd_dir_path, 'quality_status.json')

        self.__source_fhd_system_status_list \
            = self.__read_json_list(self.__source_option_variation_fhd_dir_path, 'system_status.json')
        self.__source_hd_system_status_list \
            = self.__read_json_list(self.__source_option_variation_hd_dir_path, 'system_status.json')
        self.__source_hd_plus_system_status_list \
            = self.__read_json_list(self.__source_option_variation_hd_plus_dir_path, 'system_status.json')
        self.__source_qhd_system_status_list \
            = self.__read_json_list(self.__source_option_variation_qhd_dir_path, 'system_status.json')
        self.__source_uhd_system_status_list \
            = self.__read_json_list(self.__source_option_variation_uhd_dir_path, 'system_status.json')

        self.__source_fhd_present_mon_list = self.__read_presentmon_list(self.__source_option_variation_fhd_dir_path)
        self.__source_hd_present_mon_list = self.__read_presentmon_list(self.__source_option_variation_hd_plus_dir_path)
        self.__source_hd_plus_present_mon_list = self.__read_presentmon_list(self.__source_option_variation_hd_plus_dir_path)
        self.__source_qhd_present_mon_list = self.__read_presentmon_list(self.__source_option_variation_qhd_dir_path)
        self.__source_uhd_present_mon_list = self.__read_presentmon_list(self.__source_option_variation_uhd_dir_path)

    def __read_json_list(self, base_dir: str, json_filename: Optional[str] = None) -> List[Tuple[str, Any]]:
        results: List[Tuple[str, Any]] = []

        for root, dirs, files in os.walk(base_dir):
            if json_filename:
                if json_filename in files:
                    candidates = [json_filename]
                else:
                    continue
            else:
                candidates = [fn for fn in files if fn.lower().endswith(".json")]
                if not candidates:
                    continue

            parts = list(Path(root).parts)
            opt_name = next((p for p in reversed(parts) if "Option_" in p), None)
            if not opt_name:
                continue

            for name in candidates:
                file_path = os.path.join(root, name)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    results.append((opt_name, data))
                except (json.JSONDecodeError, OSError):
                    continue

        return results

    def __read_option_list(self, file_path):
        lines = []
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    lines.append(stripped)
        return lines

    def __read_option_value_files(self, base_dir):
        all_data = []

        for root, dirs, files in os.walk(base_dir):
            if "option_values.txt" in files:
                file_dict = {}
                file_path = os.path.join(root, "option_values.txt")

                with open(file_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        if ":" in line:
                            key, value = line.split(":", 1)
                            file_dict[key.strip()] = value.strip()
                        else:
                            file_dict[line] = None

                folder_name = os.path.basename(root)
                if "Option_" in folder_name:
                    all_data.append((folder_name, file_dict))

        return all_data

    def __read_presentmon_list(self, base_dir: str) -> List[Tuple[str, Any]]:
        results: List[Tuple[str, Any]] = []

        for root, dirs, files in os.walk(base_dir):
            if os.path.basename(root) == "Raw_Data":
                for file in files:
                    if "presentmon_summary_" in file and file.endswith(".json"):
                        file_path = os.path.join(root, file)
                        try:
                            with open(file_path, "r", encoding="utf-8") as f:
                                data = json.load(f)

                            parts = list(Path(root).parts)
                            opt_name = next((p for p in reversed(parts) if "Option_" in p), None)

                            if opt_name:
                                results.append((opt_name, data))

                        except (json.JSONDecodeError, OSError):
                            continue

        return results

    def __get_option1_values(self, data: List[Tuple[Any, Any]]) -> List[Any]:
        result = []
        for item in data:
            if len(item) > 1 and item[0] == "Option_1":
                result.append(item[1])
        return result[0]

    def __weighted_average(self, avg_fps_ratio: float, fps_1pct_low_ratio: float, fps_0_1pct_low_ratio: float,
                           w1: float = 0.4, w2: float = 0.3, w3: float = 0.3) -> float:

        total_weight = w1 + w2 + w3

        weighted_avg = ((avg_fps_ratio * w1) + (fps_1pct_low_ratio * w2) + (fps_0_1pct_low_ratio * w3)) / total_weight

        return weighted_avg

    def __calculate_perf_ratio(self, uhd_perf_metric_dict, qhd_perf_metric_dict, fhd_perf_metric_dict,
                               hd_perf_metric_dict, hd_plus_perf_metric_dict):
        ratios = []

        def get_ratio_from_dict(perf_dict):
            if not perf_dict or len(perf_dict) == 0:
                return None
            try:
                avg_fps = perf_dict['Option_1']['avg_fps']
                fps_1pct_low = perf_dict['Option_1']['fps_1pct_low']
                fps_0_1pct_low = perf_dict['Option_1']['fps_0_1pct_low']
                return self.__weighted_average(avg_fps, fps_1pct_low, fps_0_1pct_low)
            except (KeyError, TypeError):
                return None

        uhd_ratio = get_ratio_from_dict(uhd_perf_metric_dict)
        qhd_ratio = get_ratio_from_dict(qhd_perf_metric_dict)
        fhd_ratio = get_ratio_from_dict(fhd_perf_metric_dict)
        hd_ratio = get_ratio_from_dict(hd_perf_metric_dict)
        hd_plus_ratio = get_ratio_from_dict(hd_plus_perf_metric_dict)

        for ratio in [uhd_ratio, qhd_ratio, fhd_ratio, hd_ratio, hd_plus_ratio]:
            if ratio is not None:
                ratios.append(ratio)

        if not ratios:
            return 0.0

        source_perf_ratio = sum(ratios) / len(ratios)
        return source_perf_ratio

    def __save_diff_ratio(self, source_perf_ratio, target_perf_ratio, diff_perf_ratio):
        data = {
            "source_perf_ratio": source_perf_ratio,
            "target_perf_ratio": target_perf_ratio,
            "diff_perf_ratio": diff_perf_ratio
        }

        save_dir = "Results/Analyzer/Performance_Comparison"
        os.makedirs(save_dir, exist_ok=True)

        file_path = os.path.join(save_dir, f"perf_comparison_{self.__timestamp}.json")

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

        print(f"파일 저장 완료: {file_path}")

    def __save_metrics_to_json(self, organized_metric_dict, base_dir="Results/Analyzer/Source_Metrics"):
        os.makedirs(base_dir, exist_ok=True)

        file_path = os.path.join(base_dir, f"metrics_{self.__timestamp}.json")

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(organized_metric_dict, f, ensure_ascii=False, indent=4)

        print(f"Metrics saved successfully: {file_path}")
        return file_path

    def __save_scores(self, power_score_dict, mobile_score_dict, base_dir="Results/Analyzer/Source_Score"):
        os.makedirs(base_dir, exist_ok=True)

        power_path = os.path.join(base_dir, f"power_score_{self.__timestamp}.json")
        mobile_path = os.path.join(base_dir, f"mobile_score_{self.__timestamp}.json")

        def _save_json(data_dict, path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data_dict, f, ensure_ascii=False, indent=4)

        _save_json(power_score_dict, power_path)
        _save_json(mobile_score_dict, mobile_path)

        print(f"Scores saved successfully:\n - {power_path}\n - {mobile_path}")
        return {"power": power_path, "mobile": mobile_path}

    def __find_highest_from_sorted_dicts(self, sorted_by_power, sorted_by_mobile) -> tuple:
        highest_power = {"resolution": None, "option": None, "value": float("-inf")}
        for res, opt in sorted_by_power.items():
            if not opt:
                continue
            first_opt, first_val = next(iter(opt.items()))
            if first_val["power"] > highest_power["value"]:
                highest_power = {"resolution": res, "option": first_opt, "value": first_val["power"]}

        highest_mobile = {"resolution": None, "option": None, "value": float("-inf")}
        for res, opt in sorted_by_mobile.items():
            if not opt:
                continue
            first_opt, first_val = next(iter(opt.items()))
            if first_val["mobile"] > highest_mobile["value"]:
                highest_mobile = {"resolution": res, "option": first_opt, "value": first_val["mobile"]}

        return highest_power, highest_mobile

    def __save_highest_scores(self, highest_power, highest_mobile, base_dir="Results/Analyzer/Source_Score"):
        os.makedirs(base_dir, exist_ok=True)

        power_path = os.path.join(base_dir, f"highest_power_{self.__timestamp}.json")
        mobile_path = os.path.join(base_dir, f"highest_mobile_{self.__timestamp}.json")

        def _save_json(data, path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)

        _save_json(highest_power, power_path)
        _save_json(highest_mobile, mobile_path)

        print(f"Highest scores saved successfully:\n - {power_path}\n - {mobile_path}")
        return {"power_path": power_path, "mobile_path": mobile_path}

    def __cluster_options_by_bang(self, root_dir="Results/Analyzer/Source_GPU/Option_Variations",
                                  exclude_options=("Option_1",), filename="option_values.txt",) -> tuple:
        pattern_full = regex.compile(r"^\s*([^:]+?)\s*:\s*(.*?)\s*\(!\)\s*$", regex.IGNORECASE)
        pattern_loose = regex.compile(r"^\s*([^:]+?)\s*:\s*(.*)$")

        clusters = defaultdict(lambda: defaultdict(list))
        details = defaultdict(lambda: defaultdict(list))

        if not os.path.isdir(root_dir):
            raise FileNotFoundError(f"Not found: {root_dir}")

        for res in sorted(os.listdir(root_dir)):
            res_path = os.path.join(root_dir, res)
            if not os.path.isdir(res_path):
                continue

            for opt in sorted(os.listdir(res_path)):
                if opt in exclude_options or not opt.startswith("Option_"):
                    continue

                txt_path = os.path.join(res_path, opt, filename)
                if not os.path.isfile(txt_path):
                    continue

                try:
                    with open(txt_path, "r", encoding="utf-8") as f:
                        lines = f.readlines()
                except UnicodeDecodeError:
                    with open(txt_path, "r", encoding="cp949") as f:
                        lines = f.readlines()

                for line in lines:
                    if "(!)" not in line:
                        continue
                    s = line.strip()

                    m = pattern_full.match(s)
                    if m:
                        key = m.group(1).strip()
                        val = m.group(2).strip()
                    else:
                        m2 = pattern_loose.match(s)
                        if not m2:
                            continue
                        key = m2.group(1).strip()
                        val = m2.group(2).strip()

                    clusters[key][res].append(opt)
                    details[key][res].append({"option": opt, "value": val, "line": s})

        clusters = {k: dict(v) for k, v in clusters.items()}
        details = {k: dict(v) for k, v in details.items()}

        return clusters, details

    def __save_option_prediction_result(self, result: dict, save_dir = None) -> None:
        if save_dir is None:
            print('No save dir specified.')
        else:
            os.makedirs(save_dir, exist_ok=True)

            filename = f"option_prediction_{self.__timestamp}.json"
            save_path = os.path.join(save_dir, filename)

            try:
                with open(save_path, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=4)
                print(f"Option prediction saved successfully:\n - {save_path}")
            except Exception as e:
                print(f"Failed to save option prediction: {e}")

    def __pick_optimal_combo_by_power_unified(self, details, score_dict, diff_perf_ratio: float = 0.0,
                                              baseline_key: str = "Option_0") -> dict:
        """
        해상도(fhd, hd, hd_plus, qhd, uhd)별 후보를 만든 뒤
        'predicted_power'가 가장 높은 해상도 하나를 글로벌 베스트로 선택한다.
        - 반환에 'final_recommendation'을 추가: 최종 해상도 + 그 해상도 내 옵션 조합
        """

        import numpy as np

        def _norm_res(s: str) -> str:
            m = s.strip().lower().replace(" ", "_").replace("-", "_")
            if m in {"hd_plus", "hdplus", "hd_pls"}: return "hd_plus"
            if m in {"fhd", "full_hd"}: return "fhd"
            if m in {"qhd", "quad_hd"}: return "qhd"
            if m in {"uhd", "4k"}: return "uhd"
            if m == "hd": return "hd"
            return m

        # --- 1) details/score_dict 키 정규화 ---
        normalized_details = {}
        for main_key, res_map in details.items():
            new_res_map = {}
            for res_key, items in res_map.items():
                new_res_map[_norm_res(res_key)] = items
            normalized_details[main_key] = new_res_map

        score_by_res = {_norm_res(r): v for r, v in score_dict.items()}

        # --- 2) 해상도별 조합 구성 & 요약 ---
        selection_by_resolution = {}
        summary = {}

        for res, opt_scores in score_by_res.items():
            if not opt_scores:
                continue

            # baseline: 지정 키가 있으면 그 점수, 없으면 중앙값
            if baseline_key in opt_scores:
                baseline = float(opt_scores[baseline_key].get("power", 0.0))
            else:
                baseline = float(np.median([d.get("power", 0.0) for d in opt_scores.values()]))

            per_key_choice = {}
            deltas = []

            # 옵션 카테고리별(=details의 main_key)로 그 해상도에서 power 최대인 옵션 고르기
            for main_key, res_map in normalized_details.items():
                if res not in res_map:
                    continue

                best_item, best_power = None, float("-inf")
                for c in res_map[res]:
                    opt = c["option"]
                    p = float(opt_scores.get(opt, {}).get("power", float("-inf")))
                    if p > best_power:
                        best_power, best_item = p, c

                if best_item is None:
                    continue

                delta = best_power - baseline
                per_key_choice[main_key] = {
                    "option": best_item["option"],
                    "value": best_item.get("value", ""),
                    "power": best_power,
                    "delta": delta,
                }
                deltas.append((main_key, best_item["option"], delta))

            # 조합 누적 (차등 패널티: diff_perf_ratio 활용)
            deltas.sort(key=lambda x: x[2], reverse=True)
            K = max(1, len(deltas))
            denom = max(1, K - 1)

            ordered = []
            cumulative = baseline
            for i, (mk, opt, d) in enumerate(deltas):
                factor = 1.0 - diff_perf_ratio * (i / denom)
                eff_delta = d * factor
                ordered.append((mk, opt, d, eff_delta))
                cumulative += eff_delta
                per_key_choice[mk]["eff_delta"] = eff_delta

            selection_by_resolution[res] = per_key_choice
            summary[res] = {
                "baseline": baseline,
                "predicted_power": cumulative,  # 이 값을 해상도간 비교 기준으로 사용
                "order": ordered,
                "num_choices": len(per_key_choice),
            }

        # --- 3) 교차-해상도 글로벌 베스트 선택 ---
        if not summary:
            # 아무 것도 못 뽑았으면 빈 결과
            return {
                "selection_by_resolution": selection_by_resolution,
                "summary": summary,
                "final_recommendation": {}
            }

        # predicted_power가 가장 큰 해상도 선택
        best_res = max(summary.keys(), key=lambda r: summary[r]["predicted_power"])
        final_choices = selection_by_resolution.get(best_res, {})
        final_info = summary[best_res]

        # 보기 편하게 옵션 목록만도 만들어 줌
        final_options_list = [
            {"key": mk, "option": info["option"], "value": info.get("value", ""), "power": info.get("power", 0.0)}
            for mk, info in final_choices.items()
        ]

        final_recommendation = {
            "resolution": best_res,
            "predicted_power": final_info["predicted_power"],
            "baseline": final_info["baseline"],
            "num_choices": final_info["num_choices"],
            "options": final_options_list,  # 최종 해상도 내 추천 옵션들
        }

        return {
            "selection_by_resolution": selection_by_resolution,  # 참고용: 각 해상도 조합
            "summary": summary,  # 해상도별 요약
            "final_recommendation": final_recommendation  # ★ 최종 1개 해상도 + 옵션 조합
        }

    def optimize_options(self):
        source_uhd_performance_metric_dict = self._extract_performance_metrics(self.__source_uhd_present_mon_list)
        source_qhd_performance_metric_dict = self._extract_performance_metrics(self.__source_qhd_present_mon_list)
        source_fhd_performance_metric_dict = self._extract_performance_metrics(self.__source_fhd_present_mon_list)
        source_hd_performance_metric_dict = self._extract_performance_metrics(self.__source_hd_present_mon_list)
        source_hd_plus_performance_metric_dict \
            = self._extract_performance_metrics(self.__source_hd_plus_present_mon_list)

        source_perf_ratio = self.__calculate_perf_ratio(source_uhd_performance_metric_dict,
                                                        source_qhd_performance_metric_dict,
                                                        source_fhd_performance_metric_dict,
                                                        source_hd_performance_metric_dict,
                                                        source_hd_plus_performance_metric_dict)

        source_uhd_quality_metric_dict = self._extract_quality_metrics(self.__source_uhd_quality_status_list)
        source_uhd_system_status_dict = self._extract_resource_metrics(self.__source_uhd_system_status_list,
                                                                       self.__source_uhd_present_mon_list)
        source_qhd_quality_metric_dict = self._extract_quality_metrics(self.__source_qhd_quality_status_list)
        source_qhd_system_status_dict = self._extract_resource_metrics(self.__source_qhd_system_status_list,
                                                                       self.__source_qhd_present_mon_list)
        source_fhd_quality_metric_dict = self._extract_quality_metrics(self.__source_fhd_quality_status_list)
        source_fhd_system_status_dict = self._extract_resource_metrics(self.__source_fhd_system_status_list,
                                                                       self.__source_fhd_present_mon_list)
        source_hd_quality_metric_dict = self._extract_quality_metrics(self.__source_hd_quality_status_list)
        source_hd_system_status_dict = self._extract_resource_metrics(self.__source_hd_system_status_list,
                                                                       self.__source_hd_present_mon_list)
        source_hd_plus_quality_metric_dict = self._extract_quality_metrics(self.__source_hd_plus_quality_status_list)
        source_hd_plus_system_status_dict = self._extract_resource_metrics(self.__source_hd_plus_system_status_list,
                                                                           self.__source_hd_plus_present_mon_list)

        target_uhd_performance_metric_dict = self._extract_performance_metrics(self.__target_uhd_present_mon_list)
        target_qhd_performance_metric_dict = self._extract_performance_metrics(self.__target_qhd_present_mon_list)
        target_fhd_performance_metric_dict = self._extract_performance_metrics(self.__target_fhd_present_mon_list)
        target_hd_performance_metric_dict = self._extract_performance_metrics(self.__target_hd_present_mon_list)
        target_hd_plus_performance_metric_dict \
            = self._extract_performance_metrics(self.__target_hd_plus_present_mon_list)

        target_perf_ratio = self.__calculate_perf_ratio(target_uhd_performance_metric_dict,
                                                        target_qhd_performance_metric_dict,
                                                        target_fhd_performance_metric_dict,
                                                        target_hd_performance_metric_dict,
                                                        target_hd_plus_performance_metric_dict)

        target_uhd_quality_metric_dict = self._extract_quality_metrics(self.__target_uhd_quality_status_list)
        target_uhd_system_status_dict = self._extract_resource_metrics(self.__target_uhd_system_status_list,
                                                                       self.__target_uhd_present_mon_list)
        target_qhd_quality_metric_dict = self._extract_quality_metrics(self.__target_qhd_quality_status_list)
        target_qhd_system_status_dict = self._extract_resource_metrics(self.__target_qhd_system_status_list,
                                                                       self.__target_qhd_present_mon_list)
        target_fhd_quality_metric_dict = self._extract_quality_metrics(self.__target_fhd_quality_status_list)
        target_fhd_system_status_dict = self._extract_resource_metrics(self.__target_fhd_system_status_list,
                                                                       self.__target_fhd_present_mon_list)
        target_hd_quality_metric_dict = self._extract_quality_metrics(self.__target_hd_quality_status_list)
        target_hd_system_status_dict = self._extract_resource_metrics(self.__target_hd_system_status_list,
                                                                       self.__target_hd_present_mon_list)
        target_hd_plus_quality_metric_dict = self._extract_quality_metrics(self.__target_hd_plus_quality_status_list)
        target_hd_plus_system_status_dict = self._extract_resource_metrics(self.__target_hd_plus_system_status_list,
                                                                           self.__target_hd_plus_present_mon_list)

        target_organized_metric_dict = self._organize_metrics(target_uhd_performance_metric_dict,
                                                              target_qhd_performance_metric_dict,
                                                              target_fhd_performance_metric_dict,
                                                              target_hd_performance_metric_dict,
                                                              target_hd_plus_performance_metric_dict,
                                                              target_uhd_quality_metric_dict,
                                                              target_qhd_quality_metric_dict,
                                                              target_fhd_quality_metric_dict,
                                                              target_hd_quality_metric_dict,
                                                              target_hd_plus_quality_metric_dict,
                                                              target_uhd_system_status_dict,
                                                              target_qhd_system_status_dict,
                                                              target_fhd_system_status_dict,
                                                              target_hd_system_status_dict,
                                                              target_hd_plus_system_status_dict)

        self.__save_metrics_to_json(target_organized_metric_dict, 'Results/Analyzer/Target_Metrics')

        # ---------------------------------------------------------------------------------------------------------

        target_score_dict = self._calculate_metrics(target_organized_metric_dict)
        target_sorted_by_power = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["power"], reverse=True))
            for res, opt in target_score_dict.items()
        }
        target_sorted_by_mobile = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["mobile"], reverse=True))
            for res, opt in target_score_dict.items()
        }
        self.__save_scores(target_sorted_by_power, target_sorted_by_mobile, 'Results/Analyzer/Target_Score')

        target_highest_power, target_highest_mobile = self.__find_highest_from_sorted_dicts(target_sorted_by_power,
                                                                                            target_sorted_by_mobile)
        self.__save_highest_scores(target_highest_power, target_highest_mobile, 'Results/Analyzer/Target_Score')

        clusters, details \
            = self.__cluster_options_by_bang(root_dir="Results/Analyzer/Source_GPU/Option_Variations",
                                             exclude_options=("Option_1",))

        # ---------------------------------------------------------------------------------------------------------

        diff_perf_ratio = (target_perf_ratio - source_perf_ratio) / source_perf_ratio
        self.__save_diff_ratio(source_perf_ratio, target_perf_ratio, diff_perf_ratio)

        source_organized_metric_dict = self._organize_metrics(source_uhd_performance_metric_dict,
                                                              source_qhd_performance_metric_dict,
                                                              source_fhd_performance_metric_dict,
                                                              source_hd_performance_metric_dict,
                                                              source_hd_plus_performance_metric_dict,
                                                              source_uhd_quality_metric_dict,
                                                              source_qhd_quality_metric_dict,
                                                              source_fhd_quality_metric_dict,
                                                              source_hd_quality_metric_dict,
                                                              source_hd_plus_quality_metric_dict,
                                                              source_uhd_system_status_dict,
                                                              source_qhd_system_status_dict,
                                                              source_fhd_system_status_dict,
                                                              source_hd_system_status_dict,
                                                              source_hd_plus_system_status_dict)

        self.__save_metrics_to_json(source_organized_metric_dict)

        source_score_dict = self._calculate_metrics(source_organized_metric_dict)
        source_sorted_by_power = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["power"], reverse=True))
            for res, opt in source_score_dict.items()
        }
        source_sorted_by_mobile = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["mobile"], reverse=True))
            for res, opt in source_score_dict.items()
        }
        self.__save_scores(source_sorted_by_power, source_sorted_by_mobile)

        source_highest_power, source_highest_mobile = self.__find_highest_from_sorted_dicts(source_sorted_by_power,
                                                                                            source_sorted_by_mobile)
        self.__save_highest_scores(source_highest_power, source_highest_mobile)

        source_optimal_option_info_dict = self.__pick_optimal_combo_by_power_unified(details, source_score_dict)
        self.__save_option_prediction_result(source_optimal_option_info_dict,
                                             'Results/Analyzer/Option_Prediction/Source')

        target_optimal_option_info_dict \
            = self.__pick_optimal_combo_by_power_unified(details, source_score_dict, diff_perf_ratio)
        self.__save_option_prediction_result(target_optimal_option_info_dict,'Results/Analyzer/Option_Prediction/Target')

    def _read_target_json(self, base_dir, pattern=None):
        for root, _, files in os.walk(base_dir):
            for f in files:
                if not f.endswith(".json"):
                    continue
                if pattern and pattern not in f:
                    continue
                path = os.path.join(root, f)
                try:
                    with open(path, "r", encoding="utf-8") as fp:
                        return json.load(fp)
                except Exception:
                    continue
        return {}

    def __prepare_metrics_for_resolution(self, resolution: str, perf_metrics: Optional[Dict[str, Dict[str, Any]]] = None,
                                         quality_metrics: Optional[Dict[str, Dict[str, Any]]] = None,
                                         system_metrics: Optional[Dict[str, Dict[str, Any]]] = None, *,
                                         present_mon_metrics: Optional[Dict[str, Dict[str, Any]]] = None,  # alias 지원
    ) -> Tuple[
        Optional[dict], Optional[dict], Optional[dict], Optional[dict], Optional[dict],
        Optional[dict], Optional[dict], Optional[dict], Optional[dict], Optional[dict],
        Optional[dict], Optional[dict], Optional[dict], Optional[dict], Optional[dict]
    ]:
        if perf_metrics is None and present_mon_metrics is not None:
            perf_metrics = present_mon_metrics

        valid_res = ("uhd", "qhd", "fhd", "hd", "hd_plus")
        if resolution not in valid_res:
            raise ValueError(f"Unknown resolution '{resolution}'. Choose one of {valid_res}.")

        if perf_metrics is not None and not isinstance(perf_metrics, dict):
            perf_metrics = None
        if quality_metrics is not None and not isinstance(quality_metrics, dict):
            quality_metrics = None
        if system_metrics is not None and not isinstance(system_metrics, dict):
            system_metrics = None

        perf = {r: None for r in valid_res}
        qual = {r: None for r in valid_res}
        syst = {r: None for r in valid_res}

        perf[resolution] = perf_metrics
        qual[resolution] = quality_metrics
        syst[resolution] = system_metrics

        return (
            perf["uhd"], perf["qhd"], perf["fhd"], perf["hd"], perf["hd_plus"],
            qual["uhd"], qual["qhd"], qual["fhd"], qual["hd"], qual["hd_plus"],
            syst["uhd"], syst["qhd"], syst["fhd"], syst["hd"], syst["hd_plus"]
        )

    def compare_target_results(self, resolution: str = "fhd"):
        def _read_triplet(base_dir: str) -> tuple[dict, dict, dict]:
            pm = self._read_target_json(base_dir=base_dir, pattern="presentmon_summary")
            q = self._read_target_json(base_dir=base_dir, pattern="quality_status")
            sys = self._read_target_json(base_dir=base_dir, pattern="system_status")
            return pm if isinstance(pm, dict) else {}, \
                q if isinstance(q, dict) else {}, \
                sys if isinstance(sys, dict) else {}

        def _normalize_triplet(pm_raw: dict, q_raw: dict, sys_raw: dict, opt_name: str):
            pm_list = [(opt_name, pm_raw)] if pm_raw else []
            qual_list = [(opt_name, q_raw)] if q_raw else []
            sys_list = [(opt_name, sys_raw)] if sys_raw else []

            perf = self._extract_performance_metrics(pm_list) if pm_list else None
            qual = self._extract_quality_metrics(qual_list) if qual_list else None

            system = self._extract_resource_metrics(sys_list, pm_list) if sys_list else None
            return perf, qual, system

        def _organize_single(pm_raw: dict, q_raw: dict, sys_raw: dict, opt_name: str):
            perf, qual, system = _normalize_triplet(pm_raw, q_raw, sys_raw, opt_name)
            args = self.__prepare_metrics_for_resolution(
                resolution=resolution,
                perf_metrics=perf,
                quality_metrics=qual,
                system_metrics=system
            )
            return self._organize_metrics(*args)

        applied_pm, applied_q, applied_sys = _read_triplet(
            "Results/Analyzer/Target_Experiment/Applied_Option/Raw_Data"
        )
        highest_pm, highest_q, highest_sys = _read_triplet(
            "Results/Analyzer/Target_Experiment/Highest_Option/Raw_Data"
        )
        middle_pm, middle_q, middle_sys = _read_triplet(
            "Results/Analyzer/Target_Experiment/Middle_Option/Raw_Data"
        )
        lowest_pm, lowest_q, lowest_sys = _read_triplet(
            "Results/Analyzer/Target_Experiment/Lowest_Option/Raw_Data"
        )

        organized_applied = _organize_single(applied_pm, applied_q, applied_sys, "Applied_Option")
        organized_highest = _organize_single(highest_pm, highest_q, highest_sys, "Highest_Option")
        organized_middle = _organize_single(middle_pm, middle_q, middle_sys, "Middle_Option")
        organized_lowest = _organize_single(lowest_pm, lowest_q, lowest_sys, "Lowest_Option")

        self.__save_metrics_to_json(organized_applied, 'Results/Analyzer/Target_Experiment/Applied_Option/Analysis')
        self.__save_metrics_to_json(organized_highest, 'Results/Analyzer/Target_Experiment/Highest_Option/Analysis')
        self.__save_metrics_to_json(organized_middle, 'Results/Analyzer/Target_Experiment/Middle_Option/Analysis')
        self.__save_metrics_to_json(organized_lowest, 'Results/Analyzer/Target_Experiment/Lowest_Option/Analysis')

        applied_score_dict = self._calculate_metrics(organized_applied)
        applied_sorted_by_power = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["power"], reverse=True))
            for res, opt in applied_score_dict.items()
        }
        applied_sorted_by_mobile = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["mobile"], reverse=True))
            for res, opt in applied_score_dict.items()
        }
        self.__save_scores(applied_sorted_by_power, applied_sorted_by_mobile,
                           'Results/Analyzer/Target_Experiment/Applied_Option/Analysis')

        highest_score_dict = self._calculate_metrics(organized_highest)
        highest_sorted_by_power = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["power"], reverse=True))
            for res, opt in highest_score_dict.items()
        }
        highest_sorted_by_mobile = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["mobile"], reverse=True))
            for res, opt in highest_score_dict.items()
        }
        self.__save_scores(highest_sorted_by_power, highest_sorted_by_mobile,
                           'Results/Analyzer/Target_Experiment/Highest_Option/Analysis')

        middle_score_dict = self._calculate_metrics(organized_middle)
        middle_sorted_by_power = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["power"], reverse=True))
            for res, opt in middle_score_dict.items()
        }
        middle_sorted_by_mobile = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["mobile"], reverse=True))
            for res, opt in middle_score_dict.items()
        }
        self.__save_scores(middle_sorted_by_power, middle_sorted_by_mobile,
                           'Results/Analyzer/Target_Experiment/Middle_Option/Analysis')

        lowest_score_dict = self._calculate_metrics(organized_lowest)
        lowest_sorted_by_power = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["power"], reverse=True))
            for res, opt in lowest_score_dict.items()
        }
        lowest_sorted_by_mobile = {
            res: dict(sorted(opt.items(), key=lambda x: x[1]["mobile"], reverse=True))
            for res, opt in lowest_score_dict.items()
        }
        self.__save_scores(lowest_sorted_by_power, lowest_sorted_by_mobile,
                           'Results/Analyzer/Target_Experiment/Lowest_Option/Analysis')

        applied_highest_power, applied_highest_mobile = self.__find_highest_from_sorted_dicts(applied_sorted_by_power,
                                                                                            applied_sorted_by_mobile)
        self.__save_highest_scores(applied_highest_power, applied_highest_mobile,
                                   'Results/Analyzer/Target_Experiment/Applied_Option/Analysis')

        highest_highest_power, highest_highest_mobile = self.__find_highest_from_sorted_dicts(highest_sorted_by_power,
                                                                                              highest_sorted_by_mobile)
        self.__save_highest_scores(highest_highest_power, highest_highest_mobile,
                                   'Results/Analyzer/Target_Experiment/Highest_Option/Analysis')

        middle_highest_power, middle_highest_mobile = self.__find_highest_from_sorted_dicts(middle_sorted_by_power,
                                                                                            middle_sorted_by_mobile)
        self.__save_highest_scores(middle_highest_power, middle_highest_mobile,
                                   'Results/Analyzer/Target_Experiment/Middle_Option/Analysis')

        lowest_highest_power, lowest_highest_mobile = self.__find_highest_from_sorted_dicts(lowest_sorted_by_power,
                                                                                            lowest_sorted_by_mobile)
        self.__save_highest_scores(lowest_highest_power, lowest_highest_mobile,
                                   'Results/Analyzer/Target_Experiment/Lowest_Option/Analysis')

        clusters, details \
            = self.__cluster_options_by_bang(root_dir="Results/Analyzer/Source_GPU/Option_Variations",
                                             exclude_options=("Option_1",))

        applied_optimal_option_info_dict = self.__pick_optimal_combo_by_power_unified(details, applied_score_dict)
        self.__save_option_prediction_result(applied_optimal_option_info_dict,
                                             'Results/Analyzer/Target_Experiment/Applied_Option/Analysis')

        highest_optimal_option_info_dict = self.__pick_optimal_combo_by_power_unified(details, highest_score_dict)
        self.__save_option_prediction_result(highest_optimal_option_info_dict,
                                             'Results/Analyzer/Target_Experiment/Highest_Option/Analysis')

        middle_optimal_option_info_dict = self.__pick_optimal_combo_by_power_unified(details, middle_score_dict)
        self.__save_option_prediction_result(middle_optimal_option_info_dict,
                                             'Results/Analyzer/Target_Experiment/Middle_Option/Analysis')

        lowest_optimal_option_info_dict = self.__pick_optimal_combo_by_power_unified(details, lowest_score_dict)
        self.__save_option_prediction_result(lowest_optimal_option_info_dict,
                                             'Results/Analyzer/Target_Experiment/Lowest_Option/Analysis')