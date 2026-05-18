from __future__ import annotations

PRICE_PATTERNS = [
    "到手",
    "原价",
    "现价",
    "今天只要",
    "这个价格",
    "多少钱",
    "几块",
    "几毛",
    "元",
    "块",
    "毛",
    "折",
]

URGENCY_PATTERNS = [
    "赶紧",
    "马上",
    "现在下单",
    "现在拍",
    "先拍",
    "抓紧",
    "最后",
    "来不及",
    "不多了",
    "库存不多",
    "没多少",
]

BENEFIT_PATTERNS = [
    "送",
    "赠",
    "福利",
    "补贴",
    "包邮",
    "试用",
    "买一送一",
    "加送",
]

COMPARISON_PATTERNS = [
    "外面",
    "别家",
    "线下",
    "平时",
    "恢复原价",
    "不是这个价",
    "不建议乱买",
]

CTA_PATTERNS = [
    "下单",
    "拍它",
    "拍下",
    "链接",
    "上车",
    "想要",
    "直接拍",
]

PATTERN_GROUPS = [
    ("price", PRICE_PATTERNS, 2.0),
    ("urgency", URGENCY_PATTERNS, 1.8),
    ("benefit", BENEFIT_PATTERNS, 1.6),
    ("comparison", COMPARISON_PATTERNS, 1.2),
    ("cta", CTA_PATTERNS, 1.5),
]


def extract_segments(
    transcript: list[dict],
    keywords: list[str],
    clip_window_sec: int | float,
    max_clip_count: int,
) -> list[dict]:
    candidates = []
    normalized_keywords = [item.strip() for item in keywords if item.strip()]

    for index, segment in enumerate(transcript):
        text = segment.get("text", "").strip()
        start = float(segment.get("start", 0.0))
        end = float(segment.get("end", 0.0))

        if not text or start >= end:
            continue

        hit_keywords = [word for word in normalized_keywords if word in text]
        if not hit_keywords:
            continue

        candidates.append(
            {
                "start": max(0.0, start - clip_window_sec),
                "end": end + clip_window_sec,
                "text": text,
                "hit_keywords": hit_keywords,
                "source_segment_indexes": [index],
            }
        )

    merged_segments = merge_segments(candidates)
    scored_segments = [
        score_segment(segment, normalized_keywords) for segment in merged_segments
    ]
    scored_segments.sort(key=lambda item: (-item["score"], item["start"]))
    return scored_segments[:max_clip_count]


def merge_segments(segments: list[dict]) -> list[dict]:
    if not segments:
        return []

    ordered = sorted(segments, key=lambda item: item["start"])
    merged = [ordered[0].copy()]

    for current in ordered[1:]:
        last = merged[-1]
        if current["start"] <= last["end"]:
            last["end"] = max(last["end"], current["end"])
            last["text"] = f"{last['text']} {current['text']}".strip()
            last["hit_keywords"] = sorted(
                set(last["hit_keywords"] + current["hit_keywords"])
            )
            last["source_segment_indexes"].extend(current["source_segment_indexes"])
        else:
            merged.append(current.copy())

    return merged


def score_segment(segment: dict, normalized_keywords: list[str]) -> dict:
    text = segment["text"]
    hit_keywords = sorted({word for word in normalized_keywords if word in text})
    keyword_score = float(len(hit_keywords))
    if len(hit_keywords) > 1:
        keyword_score += 0.5 * (len(hit_keywords) - 1)

    matched_patterns = []
    pattern_score = 0.0
    for label, patterns, weight in PATTERN_GROUPS:
        hits = sorted({pattern for pattern in patterns if pattern in text})
        if not hits:
            continue
        matched_patterns.append(
            {
                "label": label,
                "hits": hits,
                "score": weight,
            }
        )
        pattern_score += weight

    if len(matched_patterns) > 1:
        pattern_score += 0.3 * (len(matched_patterns) - 1)

    total_score = round(keyword_score + pattern_score, 2)
    return {
        **segment,
        "hit_keywords": hit_keywords,
        "keyword_score": round(keyword_score, 2),
        "pattern_score": round(pattern_score, 2),
        "matched_patterns": matched_patterns,
        "score": total_score,
    }
