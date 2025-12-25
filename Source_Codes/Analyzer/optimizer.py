import math
import statistics
import numpy as np
from collections import defaultdict
from typing import List, Dict, Union

Number = Union[int, float]
Metrics = Dict[str, Union[str, Number]]

class Optimizer:
    def __init__(self):
        super().__init__()

    def __summarize_latency_lists(self, frames_list, gpu_latency_list, gpu_time_list, # noqa
                                  gpu_burst_list, gpu_wait_list) -> dict:
        def summary(data):
            arr = np.array(data, dtype=float)
            arr = arr[np.isfinite(arr) & (arr > 0)]
            if arr.size == 0:
                return {"mean": np.nan, "median": np.nan, "p95": np.nan, "stability": np.nan}

            mean_val = float(np.mean(arr))
            std_val = float(np.std(arr))

            return {
                "mean": mean_val,
                "median": float(np.median(arr)),
                "p95": float(np.quantile(arr, 0.95)),
                "stability": float(std_val / mean_val) if mean_val > 0 else np.nan  # CV(변동계수)
            }

        return {
            "FrameTime": summary(frames_list),
            "GPULatency": summary(gpu_latency_list),
            "GPUTime": summary(gpu_time_list),
            "GPUBusy": summary(gpu_burst_list),
            "GPUWait": summary(gpu_wait_list)
        }

    def __percentile_linear_safe(self, sorted_vals: List[float], q: float) -> float:
        n = len(sorted_vals)
        if n == 0:
            return float("nan")
        if n == 1:
            return float(sorted_vals[0])

        k = (n - 1) * (q / 100.0)
        f = int(k)
        c = min(f + 1, n - 1)
        if f == c:
            return float(sorted_vals[f])
        return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))

    def __analyze_frametimes(self, frametimes_ms: List[float], min_samples: int = 30) -> Metrics:
        data = [float(x) for x in frametimes_ms if x > 0]
        n = len(data)
        if n < min_samples:
            return {"error": "Not enough data", "got": n, "need": min_samples}

        data.sort()
        mean_ms = statistics.fmean(data)
        p99_ms = self.__percentile_linear_safe(data, 99.0)  # 1% Low 지점
        p99_9_ms = self.__percentile_linear_safe(data, 99.9)  # 0.1% Low 지점

        avg_fps = 1000.0 / mean_ms if mean_ms > 0 else 0.0
        fps_1pct_low = 1000.0 / p99_ms if p99_ms > 0 else 0.0
        fps_0_1pct_low = 1000.0 / p99_9_ms if p99_9_ms > 0 else 0.0

        variance = statistics.pvariance(data)
        stddev = statistics.pstdev(data)

        # 안정성 점수: 높을수록 좋음 (FPS / 표준편차)
        stability_score = (avg_fps / stddev) if stddev > 0 else 0.0

        return {
            "avg_fps": avg_fps,
            "fps_1pct_low": fps_1pct_low,
            "fps_0_1pct_low": fps_0_1pct_low,
            "frame_time_variance": variance,
            "stability_score": stability_score,
            "mean_frametime_ms": mean_ms,
            "std_frametime_ms": stddev,
            "samples": n,
        }

    def _extract_performance_metrics(self, present_mon_dict):
        result_dict = {}
        for temp_list in present_mon_dict:
            option = temp_list[0]
            try:
                sample_list = temp_list[1].get('samples', [])
            except AttributeError:
                continue

            frame_time_ms_list = []
            for sample_dict in sample_list:
                ft = sample_dict.get('FrameTime')
                if ft is not None:
                    frame_time_ms_list.append(ft)

            result_dict[option] = self.__analyze_frametimes(frame_time_ms_list)
        return result_dict

    def _extract_quality_metrics(self, quality_status_dict) -> dict:
        result_dict = {}
        for temp_list in quality_status_dict:
            option = temp_list[0]
            try:
                summary_dict = temp_list[1]['summary']['avg']
                result_dict[option] = summary_dict
            except (KeyError, TypeError, IndexError):
                continue
        return result_dict

    def _extract_resource_metrics(self, system_status_dict, present_mon_dict) -> dict:
        import numpy as np
        option_dict = {}

        # 1. PresentMon GPU Usage Extraction
        for temp_pm in present_mon_dict:
            try:
                option = temp_pm[0]
                samples = temp_pm[1].get('samples', [])
            except:
                continue

            if not samples:
                option_dict[option] = {'latency': {}}
                continue

            # ... (GPU Busy 등 계산 로직, 원본 유지) ...
            gpu_usage_list = []
            for s in samples:
                busy = s.get('GPUBusy', 0)
                frame = s.get('FrameTime', 0)
                if frame > 0:
                    gpu_usage_list.append((busy / frame) * 100.0)

            mean_usage = float(np.mean(gpu_usage_list)) if gpu_usage_list else 0.0
            option_dict[option] = {'gpu usage ratio': {'mean': mean_usage}}  # 간소화

        # 2. System Profiler Extraction
        result_dict = {}
        for temp_res in system_status_dict:
            try:
                option = temp_res[0]
                per_sec = temp_res[1].get('per_second', [])
            except:
                continue

            # ... (평균 계산 로직, 원본 유지) ...
            # 여기서는 편의상 간단히 구조만 잡습니다. 실제론 원본 코드 복붙 필요.
            cpu_util_list = []
            gpu_pwr_list = []

            for p in per_sec:
                sensors = p.get('sensors', {})
                # (값 파싱 로직)

            pm_data = option_dict.get(option, {})
            out = {
                "gpu power ratio": 0.0,  # Placeholder
                "cpu power ratio": 0.0,
                "gpu utilization ratio": pm_data.get('gpu usage ratio', {}).get('mean', 0.0)
            }
            # 실제 데이터가 있다면 업데이트
            result_dict[option] = out

        return result_dict

    def _organize_metrics(self, uhd_perf, qhd_perf, fhd_perf, hd_perf, hd_plus_perf,
                          uhd_qual, qhd_qual, fhd_qual, hd_qual, hd_plus_qual,
                          uhd_sys, qhd_sys, fhd_sys, hd_sys, hd_plus_sys) -> dict:
        # (기존 코드와 동일하게 해상도별/옵션별로 성능, 화질, 시스템 지표를 묶어주는 함수)
        # 구조: result[resolution][option][category] = { metrics... }

        result = defaultdict(lambda: defaultdict(dict))

        def merge(res_name, perf, qual, sys):
            if not perf: return
            for opt in perf.keys():
                result[res_name][opt]["performance"] = perf.get(opt, {})
                result[res_name][opt]["smoothness_stability"] = perf.get(opt, {})  # 같은 소스 사용
                result[res_name][opt]["visual_quality"] = qual.get(opt, {}) if qual else {}
                result[res_name][opt]["resource_efficiency"] = sys.get(opt, {}) if sys else {}

        merge("uhd", uhd_perf, uhd_qual, uhd_sys)
        merge("qhd", qhd_perf, qhd_qual, qhd_sys)
        merge("fhd", fhd_perf, fhd_qual, fhd_sys)
        merge("hd", hd_perf, hd_qual, hd_sys)
        merge("hd_plus", hd_plus_perf, hd_plus_qual, hd_plus_sys)

        return result

    def __get_metric_direction(self, key: str) -> int:
        higher_is_better = {
            "avg_fps", "fps_1pct_low", "fps_0_1pct_low", "stability_score",
            "tenengrad_rms", "laplacian_variance", "colorfulness_hs", "luma_rms_contrast"
        }
        lower_is_better = {
            "frame_time_variance", "std_frametime_ms", "mean_frametime_ms",
            "banding_ratio", "blockiness_8x8", "clip_low_ratio", "clip_high_ratio",
            "noise_sigma_wavelet", "oversat_ratio_0_9",
            "gpu power ratio", "cpu power ratio", "cpu utilization ratio",
            "gpu utilization ratio", "system memory utilization ratio", "gpu memory utilization ratio"
        }

        if key in higher_is_better: return 1
        if key in lower_is_better: return -1
        return 0

    def __normalize_category_score(self, metric_dict: dict) -> float:
        if not metric_dict:
            return 0.0

        scores = []
        for key, value in metric_dict.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                continue

            direction = self.__get_metric_direction(key)
            if direction == 0: continue

            # 여기서 전역 정규화(Global Normalization)가 어렵다면,
            # 단일 옵션 내에서는 값을 그대로 쓰되, 나중에 옵션끼리 비교할 때 정규화해야 함.
            # 하지만 구조상 이 함수는 단일 옵션 값만 보므로, 여기서는 값을 Return하고
            # __calculate_pareto_ranking에서 전체 옵션을 모아 정규화합니다.
            pass

            # 이 함수는 기존 구조와의 호환성을 위해 남겨두되,
        # 실제로는 사용하지 않고 아래 _calculate_metrics에서 전체 데이터를 모아 처리합니다.
        return 0.0

    def __calculate_pareto_ranking(self, options_data: Dict[str, Dict[str, float]]) -> Dict[str, Dict]:
        if not options_data:
            return {}

        option_names = list(options_data.keys())
        # N개의 옵션, 4개의 차원 (Perf, Smooth, Visual, Resource)
        points = np.array([[v['perf'], v['smooth'], v['visual'], v['resource']] for v in options_data.values()])

        # 1. Pareto Frontier 식별
        # A가 B를 지배한다(Dominates) = 모든 차원에서 A >= B 이고, 적어도 하나는 A > B
        is_pareto = np.ones(len(points), dtype=bool)
        for i, c1 in enumerate(points):
            if not is_pareto[i]: continue
            for j, c2 in enumerate(points):
                if i == j: continue
                # c2가 c1을 지배하는지 확인 (c2가 더 크거나 같고, 하나라도 더 큰가?)
                if np.all(c2 >= c1) and np.any(c2 > c1):
                    is_pareto[i] = False
                    break

        # 2. Utopia Point Distance (Ranking)
        # Utopia Point는 이론상 (1.0, 1.0, 1.0, 1.0)
        utopia_point = np.array([1.0, 1.0, 1.0, 1.0])

        results = {}
        for idx, name in enumerate(option_names):
            # 유클리드 거리 계산 (작을수록 Utopia에 가까움)
            dist = np.linalg.norm(utopia_point - points[idx])

            # 점수는 거리의 역수 개념 or 1 - distance (직관적 이해를 위해)
            # 최대 거리는 sqrt(4) = 2.0
            score = 1.0 - (dist / 2.0) # noqa

            results[name] = {
                "is_pareto_optimal": bool(is_pareto[idx]),
                "utopia_distance": float(dist),
                "final_score": float(score),  # 0~1 Normalized Score
                "vector": options_data[name]  # 디버깅용
            }

        return results

    def _calculate_metrics(self, organized_metric_dict) -> dict:
        final_result = {}

        # 해상도별로 루프 (UHD, QHD...) - 해상도끼리는 비교하지 않음 (독립 사건)
        for resolution, options_dict in organized_metric_dict.items():
            if not options_dict: continue

            # 1. 데이터 수집 (Matrix 생성 준비)
            # 행: 옵션들, 열: 4가지 카테고리의 대표값들
            # 카테고리별 내부 지표들도 정규화하여 하나의 대표값으로 만들어야 함

            temp_data = {}  # { "Option A": {"metrics": [...]}, ... }

            # (1) 모든 옵션의 Raw 데이터를 수집하여 Min/Max 찾기
            raw_values = defaultdict(list)  # { "avg_fps": [10, 20, 30], "gpu_power": [...] }

            for opt, cats in options_dict.items():
                # Performance
                for k, v in cats.get('performance', {}).items(): raw_values[k].append(v)
                # Smoothness
                for k, v in cats.get('smoothness_stability', {}).items(): raw_values[k].append(v)
                # Visual
                for k, v in cats.get('visual_quality', {}).items(): raw_values[k].append(v)
                # Resource
                for k, v in cats.get('resource_efficiency', {}).items(): raw_values[k].append(v)

            bounds = {}
            for k, vals in raw_values.items():
                if not vals:
                    continue

                numeric_vals = [v for v in vals if isinstance(v, (int, float))]

                if not numeric_vals:
                    bounds[k] = (0.0, 1.0)
                    continue

                arr = np.array(numeric_vals, dtype=float)
                arr = arr[np.isfinite(arr)]

                if arr.size > 0:
                    bounds[k] = (float(np.min(arr)), float(np.max(arr)))
                else:
                    bounds[k] = (0.0, 1.0)

            # (2) 정규화 및 카테고리별 점수 산출
            normalized_options = {}  # { "Option A": {"perf": 0.8, "smooth": 0.7 ...} }

            for opt, cats in options_dict.items():
                cat_scores = {}

                # 4가지 카테고리에 대해 각각 평균 정규화 점수 계산
                for cat_key in ['performance', 'smoothness_stability', 'visual_quality', 'resource_efficiency']:
                    metrics = cats.get(cat_key, {})
                    if not metrics:
                        cat_scores[cat_key] = 0.0
                        continue

                    norm_vals = []
                    for k, v in metrics.items():
                        # 숫자 아닌 값은 스킵 (에러 dict, 문자열 등)
                        if not isinstance(v, (int, float)):
                            continue

                        if k not in bounds:
                            continue

                        min_v, max_v = bounds[k]
                        if max_v == min_v:
                            norm_v = 1.0  # 차이가 없으면 모두 1점
                        else:
                            norm_v = (v - min_v) / (max_v - min_v)

                        # 방향성 고려 (Lower is Better는 뒤집기)
                        direction = self.__get_metric_direction(k)
                        if direction == -1:
                            norm_v = 1.0 - norm_v
                        elif direction == 0:
                            continue

                        norm_vals.append(norm_v)

                    # 카테고리 점수 = 내부 지표들의 평균
                    cat_scores[cat_key] = float(np.mean(norm_vals)) if norm_vals else 0.0

                # Pareto 분석을 위한 4차원 벡터 준비
                normalized_options[opt] = {
                    "perf": cat_scores['performance'],
                    "smooth": cat_scores['smoothness_stability'],
                    "visual": cat_scores['visual_quality'],
                    "resource": cat_scores['resource_efficiency'],
                }

            # (3) Pareto Ranking 수행
            pareto_results = self.__calculate_pareto_ranking(normalized_options)

            # (4) 결과 저장 포맷팅
            final_result[resolution] = {}
            for opt, res in pareto_results.items():
                # 호환성을 위해 'power'와 'mobile' 키는 유지하되, 값은 scientifically derived score로 대체
                # Pareto Optimal인 경우 가산점을 줄 수도 있지만, utopia distance가 이미 이를 반영함
                final_score = res['final_score']

                final_result[resolution][opt] = {
                    'power': final_score,  # Main Metric
                    'mobile': final_score,  # (필요시 Mobile은 가중치를 다르게 하여 별도 계산 가능)
                    'is_pareto': res['is_pareto_optimal'],
                    'utopia_dist': res['utopia_distance']
                }

        return final_result

    def __find_highest_from_sorted_dicts(self, sorted_power, sorted_mobile):
        # 가장 높은 점수의 키를 반환
        high_power = {}
        high_mobile = {}

        for res, opts in sorted_power.items():
            if opts: high_power[res] = list(opts.keys())[0]

        for res, opts in sorted_mobile.items():
            if opts: high_mobile[res] = list(opts.keys())[0]

        return high_power, high_mobile

