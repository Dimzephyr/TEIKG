"""Original passage matching, action classification, and per-paper candidate scoring functions.
The CLI reads locally supplied, rights-cleared text and reports only action labels.
See README.md for the complete scan_document input interface and scientific scope.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
import pandas as pd


REFERENCE_HEADING = re.compile(
    r"(?im)^[ \t]*(references|bibliography|参考文献|引用文献)[ \t]*$"
)

DOI_PATTERN = re.compile(
    r"(?i)\b10\.\d{4,9}/[-._;()/:A-Z0-9]+"
)

CJK_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")

LATIN_PATTERN = re.compile(r"[A-Za-z]")

SENTENCE_SPLIT = re.compile(r"(?<=[.!?。！？；;])\s+|\n{2,}")

ACTION_PATTERN = re.compile(
    r"(?i)(?:\b("
    r"assess(?:ed|es|ing)?|evaluat(?:e|ed|es|ing)|"
    r"calculat(?:e|ed|es|ing)|comput(?:e|ed|es|ing)|"
    r"estimat(?:e|ed|es|ing)|quantif(?:y|ied|ies|ying)|"
    r"measur(?:e|ed|es|ing)|select(?:ed|s|ing)|"
    r"use(?:d|s|ing)|appl(?:y|ied|ies|ying)|"
    r"deriv(?:e|ed|es|ing)|model(?:ed|led|s|ing)"
    r")\b|"
    r"监测|评价|评估|计算|测定|测量|选取|筛选|采用|使用|模拟|反演"
    r")"
)

DEFINITION_PATTERN = re.compile(
    r"(?i)\b(defined as|definition|calculated as|computed as|formula|equation)\b|"
    r"定义为|定义是|计算公式|计算为|公式|方程"
)

CALCULATION_PATTERN = re.compile(
    r"(?i)\b(calculat(?:e|ed|es|ing)|comput(?:e|ed|es|ing)|"
    r"estimat(?:e|ed|es|ing)|quantif(?:y|ied|ies|ying)|derived?)\b|"
    r"计算|估算|量化|反演|推算"
)

VALIDATION_PATTERN = re.compile(
    r"(?i)\b(validat\w*|accuracy|RMSE|MAE|R-squared|R2|R\^2|R²|"
    r"coefficient of determination|confusion matrix|sensitivity|"
    r"cross-validation|ground truth)\b|"
    r"验证|精度|均方根误差|平均绝对误差|混淆矩阵|敏感性|实地核验"
)

SELECTION_PATTERN = re.compile(
    r"(?i)\b(select\w*|screen\w*|retain\w*|minimum data set|"
    r"principal component|PCA|LASSO)\b|"
    r"选取|筛选|保留|最小数据集|主成分"
)

LIMITATION_PATTERN = re.compile(
    r"(?i)\b(limit\w*|caveat|constraint|uncertain\w*|"
    r"not applicable|inapplicable|cannot|could not|fails? to|"
    r"site-specific|context-dependent|transferab\w*)\b|"
    r"局限|限制|不适用|不宜|不能|无法|不确定|情境依赖|场地特异|迁移"
)

BACKGROUND_PATTERN = re.compile(
    r"(?i)\b(previous studies|has been proposed|have been proposed|"
    r"widely used|commonly used|for example|such as|reviewed|"
    r"according to)\b|"
    r"已有研究|前人研究|被广泛使用|通常使用|例如|如|综述|据"
)

MONEY_PATTERN = re.compile(
    r"(?i)(?:[$€£¥￥]\s*\d|\b(?:USD|CNY|RMB|EUR|dollar|yuan)\b|"
    r"\bmonetary\b|\beconomic value\b|\bvaluation\b|\bprice\b|"
    r"货币|经济价值|价值量|价格|当量因子|支付意愿)"
)

UNIT_PATTERN = re.compile(
    r"(?i)(?:\b(?:kg|g|mg|t|ha|km2|km²|m2|m²|mm|cm|m3|m³|"
    r"gC|tC|USD|CNY|RMB)\s*(?:/|·|per)\s*"
    r"(?:ha|km2|km²|m2|m²|yr|year|a)?\b|"
    r"%|百分比|每公顷|每平方公里|吨/公顷|克碳)"
)

DIRECTION_PATTERN = re.compile(
    r"(?i)\b(positive|negative|increase|decrease|higher|lower|"
    r"optimal|threshold|inverse|direct)\b|"
    r"正向|负向|增加|降低|升高|下降|最适|阈值|正相关|负相关"
)

SCALE_PATTERN = re.compile(
    r"(?i)\b(pixel|grid|plot|site|local|landscape|regional|basin|"
    r"county|province|national|global|spatial resolution|scale)\b|"
    r"像元|格网|样地|站点|局地|景观尺度|区域尺度|流域|县域|省域|全国|全球|空间分辨率"
)

COMPOSITE_PATTERN = re.compile(
    r"(?i)\b(composite|integrated|aggregate|overall|index|indices|"
    r"indicator system|multi-criteria|multi-index)\b|"
    r"综合指数|复合指数|综合评价|指标体系|多指标|综合得分"
)

BIOPHYSICAL_PATTERN = re.compile(
    r"(?i)\b(quantity|amount|capacity|supply|yield|volume|mass|"
    r"tons?|hectares?|carbon|water|soil)\b|"
    r"实物量|供给量|产量|蓄积量|水量|土壤量|碳储量"
)

APPLICABILITY_PATTERN = re.compile(
    r"(?i)\b(applicable|suitable|adapt\w*|transfer\w*|generaliz\w*|"
    r"site-specific|context-dependent)\b|"
    r"适用|适宜|适配|迁移|推广|区域性|条件适用|情境依赖"
)

DIRECT_NINGXIA_PATTERN = re.compile(
    r"(?i)\bningxia\b|宁夏|银川|石嘴山|吴忠|固原|中卫|盐池|灵武|贺兰山|六盘山"
)

SIMILAR_REGION_PATTERN = re.compile(
    r"(?i)\b(yellow river|loess plateau|arid|semi-arid|semiarid|"
    r"dryland|northwest china|inner mongolia|xinjiang|gansu|qinghai|"
    r"desert-oasis|desert oasis)\b|"
    r"黄河|黄土高原|干旱区|半干旱|旱区|西北地区|西北干旱|"
    r"内蒙古|新疆|甘肃|青海|荒漠绿洲"
)

TOPIC_PATTERNS = {
    "生态系统健康评估": re.compile(
        r"(?i)\b(ecosystem health|ecological health|ecosystem condition|"
        r"ecological integrity|ecosystem integrity|VOR|VORS|DPSIR|PSR)\b|"
        r"生态系统健康|生态健康|生态系统状况|生态完整性|生态质量"
    ),
    "生态系统服务价值评估": re.compile(
        r"(?i)\b(ecosystem service|ecosystem services|ecosystem valuation|"
        r"ecosystem service value|ecosystem services value|ESV|InVEST|"
        r"provisioning service|regulating service|supporting service)\b|"
        r"生态系统服务|生态服务|生态系统服务价值|生态价值|生态产品价值"
    ),
}

ECOSYSTEM_PATTERNS = {
    "森林": re.compile(r"(?i)\bforest\w*|woodland\w*|tree stand\b|森林|林地|乔木林"),
    "草原": re.compile(r"(?i)\bgrassland\w*|rangeland\w*|steppe\b|prairie\b|草原|草地|牧场"),
    "农田": re.compile(r"(?i)\bcropland\w*|farmland\w*|agricultur\w*|paddy\b|农田|耕地|农业用地|水田|旱地"),
    "湿地": re.compile(r"(?i)\bwetland\w*|marsh\w*|swamp\w*|湿地|沼泽|滩地"),
    "河流": re.compile(r"(?i)\briver\w*|stream\w*|riparian\b|riverine\b|河流|河道|河岸带|溪流"),
    "湖泊": re.compile(r"(?i)\blake\w*|reservoir\w*|lacustrine\b|湖泊|湖库|水库"),
    "荒漠": re.compile(r"(?i)\bdesert\w*|dryland\w*|arid land\b|荒漠|沙地|裸地|绿洲"),
    "城市": re.compile(r"(?i)\burban\w*|city\b|cities\b|built-up\b|impervious\b|城市|城镇|建成区|不透水面"),
}

GENERIC_TITLE_PATTERN = re.compile(
    r"(?i)^(?:1[-_ ]?s2|S\d{8,}|untitled|title of the paper|layout ?1|"
    r"ecological|forestry|landscape|perspectives)\b"
)

JUNK_OCR_TITLE_PATTERN = re.compile(
    r"(?i)^(?:untitled|ecological|title of the paper|"
    r"extended author information|give appropriate credit|"
    r"the authors under exclusive licence|declarations can be found|"
    r"retained by the authors|differ from the final published version)"
)

_WORKER_CONTEXT: dict[str, Any] = {}

def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def normalize_spaces(text: str) -> str:
    return " ".join(
        unicodedata.normalize("NFKC", str(text)).replace("\u00ad", "").split()
    )

def normalize_lookup(text: str) -> str:
    return normalize_spaces(text).casefold()

def compact_title(text: str) -> str:
    return re.sub(
        r"[^0-9a-z\u3400-\u4dbf\u4e00-\u9fff]+",
        "",
        unicodedata.normalize("NFKC", str(text)).casefold(),
    )

def descriptive_title(text: str) -> bool:
    normalized = normalize_spaces(text)
    key = compact_title(normalized)
    return (
        len(key) >= 20
        and not GENERIC_TITLE_PATTERN.search(normalized)
        and not JUNK_OCR_TITLE_PATTERN.search(normalized)
    )

def title_similarity(a: str, b: str) -> float:
    first = compact_title(a)
    second = compact_title(b)
    if not first or not second:
        return 0.0
    return SequenceMatcher(None, first, second).ratio()

def title_content_score(title: str, text: str) -> float:
    title_norm = normalize_lookup(title)
    body_norm = normalize_lookup(text[:20000])
    if not title_norm or not body_norm:
        return 0.0
    title_compact = compact_title(title_norm)
    body_compact = compact_title(body_norm)
    exact = (
        1.0
        if len(title_compact) >= 18 and title_compact in body_compact
        else 0.0
    )
    stop = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "using",
        "based",
        "case",
        "study",
        "assessment",
        "analysis",
        "evaluation",
        "ecosystem",
        "ecological",
    }
    tokens = {
        token
        for token in title_norm.split()
        if len(token) >= 3 and token not in stop and not token.isdigit()
    }
    token_coverage = (
        sum(token in body_norm for token in tokens) / len(tokens)
        if tokens
        else 0.0
    )
    cjk = {char for char in title_norm if CJK_PATTERN.match(char)}
    cjk_coverage = (
        sum(char in body_norm for char in cjk) / len(cjk) if cjk else 0.0
    )
    return round(max(exact, 0.8 * token_coverage + 0.2 * cjk_coverage), 4)

def alias_pattern(alias: str) -> str:
    normalized = unicodedata.normalize("NFKC", alias.strip())
    escaped = re.escape(normalized).replace(r"\ ", r"\s+")
    if re.fullmatch(r"[A-Za-z0-9^+%./()\-\s]+", normalized):
        return rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"
    return escaped

def compile_lexicon(
    rows: Iterable[dict[str, str]],
    id_field: str,
    aliases_field: str,
    preferred_field: str,
) -> tuple[re.Pattern[str], dict[str, list[dict[str, str]]]]:
    lookup: dict[str, list[dict[str, str]]] = defaultdict(list)
    aliases: set[str] = set()
    for row in rows:
        values = [row.get(preferred_field, "")]
        values.extend(str(row.get(aliases_field, "")).split(";"))
        for raw in values:
            value = normalize_spaces(raw)
            if not value:
                continue
            key = normalize_lookup(value)
            if not any(existing.get(id_field) == row.get(id_field) for existing in lookup[key]):
                lookup[key].append(row)
            aliases.add(value)
    ordered = sorted(aliases, key=lambda value: (-len(value), value.casefold()))
    regex = re.compile(
        "|".join(f"(?:{alias_pattern(value)})" for value in ordered),
        re.IGNORECASE,
    )
    return regex, lookup

def matched_rows(
    text: str,
    regex: re.Pattern[str],
    lookup: dict[str, list[dict[str, str]]],
    id_field: str,
) -> tuple[list[str], list[dict[str, str]]]:
    matched_aliases: list[str] = []
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for match in regex.finditer(text):
        alias = normalize_spaces(match.group(0))
        key = normalize_lookup(alias)
        matched_aliases.append(alias)
        for row in lookup.get(key, []):
            identity = str(row.get(id_field, ""))
            if identity not in seen_ids:
                seen_ids.add(identity)
                rows.append(row)
    return sorted(set(matched_aliases), key=str.casefold), rows

def alias_exists(normalized_text: str, normalized_alias: str) -> bool:
    if not normalized_alias:
        return False
    ascii_boundary = bool(
        re.fullmatch(r"[a-z0-9^+%./()\-\s]+", normalized_alias)
    )
    start = normalized_text.find(normalized_alias)
    while start >= 0:
        end = start + len(normalized_alias)
        before_ok = (
            not ascii_boundary
            or start == 0
            or not normalized_text[start - 1].isalnum()
        )
        after_ok = (
            not ascii_boundary
            or end == len(normalized_text)
            or not normalized_text[end].isalnum()
        )
        if before_ok and after_ok:
            return True
        start = normalized_text.find(normalized_alias, start + 1)
    return False

def matched_rows_fast(
    text: str,
    lookup: dict[str, list[dict[str, str]]],
    id_field: str,
) -> tuple[list[str], list[dict[str, str]]]:
    normalized_text = normalize_lookup(text)
    matched_aliases: list[str] = []
    rows: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for alias, alias_rows in lookup.items():
        if not alias_exists(normalized_text, alias):
            continue
        matched_aliases.append(alias)
        for row in alias_rows:
            identity = str(row.get(id_field, ""))
            if identity not in seen_ids:
                seen_ids.add(identity)
                rows.append(row)
    return matched_aliases, rows

def split_sentences(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    normalized = re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "", normalized)
    normalized = re.sub(r"(?<![.!?。！？；;:：])\n(?=\S)", " ", normalized)
    fragments: list[str] = []
    for raw in SENTENCE_SPLIT.split(normalized):
        fragment = normalize_spaces(raw)
        if len(fragment) < 35:
            continue
        while len(fragment) > 1200:
            cut = fragment.rfind(" ", 0, 1200)
            if cut < 400:
                cut = 1200
            fragments.append(fragment[:cut].strip())
            fragment = fragment[cut:].strip()
        if len(fragment) >= 35:
            fragments.append(fragment)
    return fragments

def normalize_doi(raw: str) -> str:
    value = raw.strip().rstrip(".,;:)]}>").lower()
    return value

def classify_claim(text: str) -> str:
    if LIMITATION_PATTERN.search(text):
        return "limited"
    if VALIDATION_PATTERN.search(text):
        return "validated"
    if SELECTION_PATTERN.search(text):
        return "selected"
    if DEFINITION_PATTERN.search(text):
        return "defined"
    if CALCULATION_PATTERN.search(text):
        return "calculated"
    if ACTION_PATTERN.search(text):
        return "used"
    return "mentioned"

def challenge_flags(
    text: str, indicator_rows: list[dict[str, str]], claim_type: str
) -> list[str]:
    flags: list[str] = []
    kinds = {row.get("indicator_kind", "") for row in indicator_rows}
    if claim_type in {"mentioned", "used"} or BACKGROUND_PATTERN.search(text):
        flags.append("mention_vs_actual_use")
    if (
        claim_type in {"defined", "calculated", "validated", "selected"}
        or DEFINITION_PATTERN.search(text)
        or VALIDATION_PATTERN.search(text)
    ):
        flags.append("definition_calculation_validation")
    if (
        len(kinds) > 1
        or COMPOSITE_PATTERN.search(text)
        or any("composite" in kind for kind in kinds)
    ):
        flags.append("basic_vs_composite")
    if (
        MONEY_PATTERN.search(text)
        or BIOPHYSICAL_PATTERN.search(text)
        or any(kind in {"service_biophysical", "service_value", "model_parameter"} for kind in kinds)
    ):
        flags.append("biophysical_parameter_monetary")
    if LIMITATION_PATTERN.search(text) or APPLICABILITY_PATTERN.search(text):
        flags.append("applicability_vs_limitation")
    if UNIT_PATTERN.search(text) or DIRECTION_PATTERN.search(text) or SCALE_PATTERN.search(text):
        flags.append("unit_direction_scale")
    return flags or ["mention_vs_actual_use"]

def choose_analysis_title(canonical_title: str, ocr_title: str) -> str:
    if descriptive_title(ocr_title):
        return normalize_spaces(ocr_title)
    return normalize_spaces(canonical_title)

def scan_document(
    row: pd.Series,
    indicator_regex: re.Pattern[str],
    indicator_lookup: dict[str, list[dict[str, str]]],
    method_regex: re.Pattern[str],
    method_lookup: dict[str, list[dict[str, str]]],
    data_regex: re.Pattern[str],
    data_lookup: dict[str, list[dict[str, str]]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    elements_path = Path(str(row["elements_jsonl_path"]))
    document_id = str(row["canonical_document_id"])
    all_body_parts: list[str] = []
    front_parts: list[str] = []
    candidates: list[dict[str, Any]] = []
    seen_fragments: set[str] = set()
    indicator_counts: Counter[str] = Counter()
    method_ids: set[str] = set()
    data_ids: set[str] = set()
    claim_counts: Counter[str] = Counter()
    challenge_counts: Counter[str] = Counter()
    page_count_read = 0
    stopped_at_references = False
    page_hashes: list[str] = []

    with elements_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("element_type") != "page_text":
                continue
            page = int(item.get("page") or 0)
            text = str(item.get("text") or "")
            page_count_read += 1
            page_hashes.append(str(item.get("text_sha256") or sha256_text(text)))
            if page <= 2:
                front_parts.append(text)
            if stopped_at_references:
                continue
            reference = REFERENCE_HEADING.search(text)
            body = text[: reference.start()] if reference else text
            if reference:
                stopped_at_references = True
            if body.strip():
                all_body_parts.append(body)

            page_indicator_aliases, page_indicator_rows = matched_rows_fast(
                body, indicator_lookup, "indicator_id"
            )
            page_indicator_lookup = {
                alias: indicator_lookup[alias] for alias in page_indicator_aliases
            }
            for indicator in page_indicator_rows:
                indicator_counts[str(indicator["indicator_id"])] += 1
            page_method_aliases, page_method_rows = matched_rows_fast(
                body, method_lookup, "method_id"
            )
            page_method_lookup = {
                alias: method_lookup[alias] for alias in page_method_aliases
            }
            method_ids.update(str(item_["method_id"]) for item_ in page_method_rows)
            page_data_aliases, page_data_rows = matched_rows_fast(
                body, data_lookup, "data_id"
            )
            page_data_lookup = {
                alias: data_lookup[alias] for alias in page_data_aliases
            }
            data_ids.update(str(item_["data_id"]) for item_ in page_data_rows)

            page_candidates: list[dict[str, Any]] = []
            for fragment in split_sentences(body):
                aliases, indicator_rows = matched_rows_fast(
                    fragment,
                    page_indicator_lookup,
                    "indicator_id",
                )
                if not indicator_rows:
                    continue
                fragment_key = sha256_text(
                    f"{document_id}|{page}|{normalize_lookup(fragment)}"
                )
                if fragment_key in seen_fragments:
                    continue
                seen_fragments.add(fragment_key)
                claim_type = classify_claim(fragment)
                challenges = challenge_flags(fragment, indicator_rows, claim_type)
                matched_indicator_ids = sorted(
                    {str(item_["indicator_id"]) for item_ in indicator_rows}
                )
                matched_indicator_names = sorted(
                    {str(item_["preferred_name"]) for item_ in indicator_rows}
                )
                matched_kinds = sorted(
                    {str(item_.get("indicator_kind", "")) for item_ in indicator_rows}
                )
                method_aliases, fragment_methods = matched_rows_fast(
                    fragment, page_method_lookup, "method_id"
                )
                data_aliases, fragment_data = matched_rows_fast(
                    fragment, page_data_lookup, "data_id"
                )
                score = 0.35
                score += min(0.18, max((len(alias) for alias in aliases), default=0) / 100)
                score += 0.16 if claim_type != "mentioned" else 0.0
                score += 0.06 if any(char.isdigit() for char in fragment) else 0.0
                score += 0.05 if len(matched_indicator_ids) > 1 else 0.0
                score += 0.04 * min(3, len(challenges))
                score += 0.04 if method_aliases or data_aliases else 0.0
                page_candidates.append(
                    {
                        "fragment_id": f"FRG-{fragment_key[:16].upper()}",
                        "canonical_document_id": document_id,
                        "primary_topic": row["primary_topic"],
                        "primary_ecosystem": row["primary_ecosystem"],
                        "pdf_page": page,
                        "page_number_type": "pdf_index_1_based",
                        "source_element_id": item.get("element_id", ""),
                        "source_page_text_sha256": item.get("text_sha256", ""),
                        "fragment_text": fragment,
                        "fragment_text_sha256": sha256_text(fragment),
                        "matched_aliases": ";".join(aliases),
                        "matched_indicator_ids": ";".join(matched_indicator_ids),
                        "matched_indicator_names": ";".join(matched_indicator_names),
                        "matched_indicator_kinds": ";".join(matched_kinds),
                        "method_ids": ";".join(
                            sorted(str(value["method_id"]) for value in fragment_methods)
                        ),
                        "data_resource_ids": ";".join(
                            sorted(str(value["data_id"]) for value in fragment_data)
                        ),
                        "proposed_claim_type": claim_type,
                        "challenge_types": ";".join(challenges),
                        "machine_candidate_score": round(min(score, 0.99), 4),
                        "annotation_status": "PENDING_DOUBLE_ANNOTATION",
                        "human_gold_label": "",
                        "model_access_policy": "COORDINATOR_ONLY_BEFORE_SPLIT",
                    }
                )
                claim_counts[claim_type] += 1
                challenge_counts.update(challenges)
            page_candidates.sort(
                key=lambda value: (
                    -float(value["machine_candidate_score"]),
                    value["fragment_id"],
                )
            )
            candidates.extend(page_candidates[:8])

    candidates.sort(
        key=lambda value: (
            -float(value["machine_candidate_score"]),
            int(value["pdf_page"]),
            value["fragment_id"],
        )
    )
    candidates = candidates[:40]
    body_text = "\n".join(all_body_parts)
    front_text = "\n".join(front_parts)
    language_text = body_text[:40000]
    cjk_count = len(CJK_PATTERN.findall(language_text))
    latin_count = len(LATIN_PATTERN.findall(language_text))
    script_total = cjk_count + latin_count
    cjk_rate = cjk_count / script_total if script_total else 0.0
    language = (
        "zh"
        if cjk_rate >= 0.12 or (cjk_count >= 1200 and cjk_rate >= 0.04)
        else "en"
    )
    region_text = front_text[:30000]
    if DIRECT_NINGXIA_PATTERN.search(region_text):
        regional_fit = "direct_ningxia"
    elif SIMILAR_REGION_PATTERN.search(region_text):
        regional_fit = "similar_arid_region"
    else:
        regional_fit = "general_transfer"
    dois = [normalize_doi(match.group(0)) for match in DOI_PATTERN.finditer(front_text)]
    doi = dois[0] if dois else ""
    topic_hits = {
        topic: len(pattern.findall(body_text))
        for topic, pattern in TOPIC_PATTERNS.items()
    }
    ecosystem_hits = {
        ecosystem: len(pattern.findall(body_text))
        for ecosystem, pattern in ECOSYSTEM_PATTERNS.items()
    }
    relevance_score = (
        2.0 * math.log1p(len(indicator_counts))
        + 1.2 * math.log1p(sum(indicator_counts.values()))
        + 0.8 * math.log1p(len(method_ids))
        + 0.7 * math.log1p(len(data_ids))
        + 1.0 * math.log1p(sum(claim_counts[value] for value in claim_counts if value != "mentioned"))
        + 0.7 * math.log1p(topic_hits.get(str(row["primary_topic"]), 0))
        + 0.5 * math.log1p(ecosystem_hits.get(str(row["primary_ecosystem"]), 0))
        + (0.8 if regional_fit == "direct_ningxia" else 0.3 if regional_fit == "similar_arid_region" else 0.0)
    )
    canonical_title = str(row["canonical_title"])
    ocr_title = str(row.get("ocr_title") or "")
    analysis_title = choose_analysis_title(canonical_title, ocr_title)
    profile = {
        "canonical_document_id": document_id,
        "analysis_title": analysis_title,
        "canonical_title": canonical_title,
        "ocr_title": ocr_title,
        "author_text": row["author_text"],
        "year": int(row["year"]),
        "primary_topic": row["primary_topic"],
        "primary_ecosystem": row["primary_ecosystem"],
        "catalog_topics": row["catalog_topics"],
        "catalog_ecosystem_types": row["catalog_ecosystem_types"],
        "canonical_relative_path": row["canonical_relative_path"],
        "source_file_absolute": row["source_file_absolute"],
        "markdown_path": row["markdown_path"],
        "elements_jsonl_path": row["elements_jsonl_path"],
        "source_sha256": row["source_sha256"],
        "markdown_sha256": row["markdown_sha256"],
        "rep_id": row["rep_id"],
        "qa_status": row["qa_status"],
        "pdf_page_count": int(row["pdf_page_count"]),
        "pages_read": page_count_read,
        "page_hash_chain_sha256": sha256_text("|".join(page_hashes)),
        "stopped_at_references": stopped_at_references,
        "doi_normalized": doi,
        "language": language,
        "cjk_character_count_first_40k": cjk_count,
        "latin_character_count_first_40k": latin_count,
        "cjk_script_rate_first_40k": round(cjk_rate, 6),
        "regional_fit": regional_fit,
        "indicator_unique_count": len(indicator_counts),
        "indicator_page_hit_count": sum(indicator_counts.values()),
        "method_unique_count": len(method_ids),
        "data_resource_unique_count": len(data_ids),
        "candidate_fragment_count": len(candidates),
        "nonmention_candidate_count": sum(
            claim_counts[value] for value in claim_counts if value != "mentioned"
        ),
        "validation_candidate_count": claim_counts["validated"],
        "limitation_candidate_count": claim_counts["limited"],
        "money_challenge_count": challenge_counts[
            "biophysical_parameter_monetary"
        ],
        "unit_scale_challenge_count": challenge_counts["unit_direction_scale"],
        "topic_text_hit_count": topic_hits.get(str(row["primary_topic"]), 0),
        "ecosystem_text_hit_count": ecosystem_hits.get(
            str(row["primary_ecosystem"]), 0
        ),
        "content_title_match_score": title_content_score(
            canonical_title, front_text
        ),
        "relevance_score": round(relevance_score, 6),
    }
    return profile, candidates

def initialize_scan_worker(
    indicator_records: list[dict[str, str]],
    method_records: list[dict[str, str]],
    data_records: list[dict[str, str]],
) -> None:
    indicator_regex, indicator_lookup = compile_lexicon(
        indicator_records,
        "indicator_id",
        "aliases",
        "preferred_name",
    )
    method_regex, method_lookup = compile_lexicon(
        method_records,
        "method_id",
        "aliases",
        "preferred_name",
    )
    data_regex, data_lookup = compile_lexicon(
        data_records,
        "data_id",
        "aliases",
        "preferred_name",
    )
    _WORKER_CONTEXT.update(
        {
            "indicator_regex": indicator_regex,
            "indicator_lookup": indicator_lookup,
            "method_regex": method_regex,
            "method_lookup": method_lookup,
            "data_regex": data_regex,
            "data_lookup": data_lookup,
        }
    )

def scan_document_worker(
    row: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return scan_document(
        pd.Series(row),
        _WORKER_CONTEXT["indicator_regex"],
        _WORKER_CONTEXT["indicator_lookup"],
        _WORKER_CONTEXT["method_regex"],
        _WORKER_CONTEXT["method_lookup"],
        _WORKER_CONTEXT["data_regex"],
        _WORKER_CONTEXT["data_lookup"],
    )

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('passages', type=Path, help='UTF-8 text, one self-supplied passage per line.')
    args=parser.parse_args()
    for index, passage in enumerate(args.passages.read_text(encoding='utf8').splitlines(), start=1):
        if passage.strip():
            print(index, classify_claim(passage), sep='\t')

if __name__=='__main__':
    main()
