"""Deterministic report exports using standard, dependency-free formats."""

import csv
import io
import json
import zipfile
from xml.etree.ElementTree import Element, SubElement, tostring

LABELS = {
    "report_id": "보고서 ID",
    "created_at": "생성 시각",
    "as_of": "기준 시각 UTC",
    "as_of_kst": "기준 시각 KST",
    "algorithm_version": "알고리즘 버전",
    "parameters": "설정",
    "validation_status": "검증 상태",
    "id": "지표 코드",
    "unit": "단위",
    "currency": "통화",
    "calendar": "관측일 기준",
    "price_basis": "가격 기준",
    "frequency": "관측 주기",
    "source": "공급원",
    "institution": "원천 기관",
    "source_url": "출처 주소",
    "citation": "출처 표기",
    "quality": "입력 품질",
    "freshness": "최신성",
    "change": "전기 대비 차이",
    "change_unit": "차이 단위",
    "latest": "최신 관측",
    "previous": "이전 관측",
    "observation_date": "관측일",
    "value": "값",
    "release_at": "발표 시각",
    "retrieved_at": "수집 시각",
    "available_at": "이용 가능 시각",
    "point_in_time_verified": "당시 정보 재현 검증",
    "fetch_run_id": "수집 실행 ID",
    "revision_id": "수정본 ID",
    "indicator_id": "지표 코드",
    "evaluated_at": "평가 시각",
    "last_saved_run_id": "최근 저장 위험 실행 ID",
    "rule_id": "규칙 ID",
    "version": "규칙 버전",
    "status": "판정",
    "reason": "근거",
    "evidence": "입력 근거",
    "thresholds": "임계값",
    "persistence": "지속 횟수",
    "metric": "계산 방식",
    "stale_after_days": "허용 지연 일수",
    "observation_dates": "입력 관측일",
    "input_revision_ids": "입력 수정본 ID",
    "metric_values": "계산값",
    "components": "구성 규칙",
    "aggregation": "결합 방식",
    "WATCH": "관찰",
    "WARNING": "경고",
    "CRITICAL": "심각",
    "run_id": "실행 ID",
    "mode": "분석 모드",
    "sample_count": "표본 수",
    "used_start": "실제 시작일",
    "used_end": "실제 종료일",
    "start": "시작일",
    "end": "종료일",
    "pearson": "Pearson",
    "spearman": "Spearman",
    "splits": "평가 구간",
    "definition": "사건 정의",
    "name": "구간",
    "metrics": "선택 규칙",
    "baseline": "비교 기준",
    "eligible_months": "평가 가능 월",
    "unknown_months": "판정 불가 월",
    "censored_months": "기간 부족 월",
    "alerts": "경보 수",
    "events": "사건 수",
    "hits": "적중",
    "false_alarms": "미적중 경보",
    "misses": "미탐 사건",
    "precision": "정밀도",
    "recall": "재현율",
    "false_alarm_rate": "오경보율",
    "mean_lead_months": "평균 선행 개월",
    "negative_opportunities": "무사건 평가 월",
    "false_positive_opportunities": "무사건 월 중 경보",
    "target_indicator_id": "정답 지표",
    "target_change_pp": "사건 상승폭 %p",
    "horizon_months": "예측 기간 개월",
    "target_revision_policy": "정답 수정본 기준",
    "decision_frequency": "판정 주기",
    "event_policy": "사건 집계 기준",
    "alert_policy": "경보 집계 기준",
    "rules": "규칙 정의",
    "kind": "종류",
}


def display_unit(indicator, difference=False):
    unit = indicator["unit"]
    return {
        "percent": "%p" if difference else "%",
        "index": "포인트",
        "krw_per_gram": "원/g",
        "usd_per_troy_ounce": "USD/트로이온스",
    }.get(unit, unit)


def report_rows(report):
    rows = []

    def add(section, label, value):
        if isinstance(value, dict):
            for key, child in value.items():
                add(section, label + " · " + LABELS.get(key, key), child)
            if not value:
                add(section, label, "기록 없음")
            return
        if isinstance(value, list):
            for index, child in enumerate(value, 1):
                add(section, label + " [" + str(index) + "]", child)
            if not value:
                add(section, label, "기록 없음")
            return
        if value is None:
            value = "산출 불가"
        rows.append({"section": section, "label": label, "value": str(value)})

    overview = report["snapshot"]["overview"]["items"]
    risks = report["snapshot"]["risks"]
    for item in overview:
        indicator, latest = item["indicator"], item["latest"]
        value = (
            "값 없음"
            if latest is None or latest["value"] is None
            else latest["value"] + " " + display_unit(indicator)
        )
        observed = latest["observation_date"] if latest else "관측 없음"
        add(
            "핵심 현황",
            indicator["country"] + " · " + indicator["id"],
            f"{value} · {observed} · {item['quality']} · {item['freshness']}",
        )
    for result in risks["evaluations"]:
        add(
            "핵심 위험 판정",
            result["label"],
            result["status"]
            + " · 입력 "
            + result["quality"]
            + " · "
            + result["validation_status"],
        )

    for key in (
        "report_id",
        "created_at",
        "as_of",
        "as_of_kst",
        "algorithm_version",
        "parameters",
        "validation_status",
    ):
        add("보고서", LABELS[key], report[key])
    for item in overview:
        indicator = item["indicator"]
        section = indicator["country"] + " · " + indicator["name"]
        for key in (
            "id",
            "unit",
            "frequency",
            "source",
            "institution",
            "source_url",
            "citation",
        ):
            add(section, LABELS[key], indicator[key])
        if indicator.get("currency"):
            add(section, LABELS["currency"], indicator["currency"])
        for key in ("definition", "calendar", "price_basis"):
            if indicator.get(key):
                add(section, LABELS[key], indicator[key])
        for key in ("quality", "freshness", "change"):
            add(section, LABELS[key], item[key])
        add(
            section,
            LABELS["change_unit"],
            item.get("change_unit", display_unit(indicator, difference=True)),
        )
        for prefix in ("latest", "previous"):
            observation = item[prefix]
            if observation is None:
                add(section, LABELS[prefix], None)
            else:
                for key, value in observation.items():
                    add(section, LABELS[prefix] + " · " + LABELS.get(key, key), value)
    add("위험 평가", LABELS["evaluated_at"], risks["evaluated_at"])
    add("위험 평가", LABELS["last_saved_run_id"], risks["last_saved_run_id"])
    for result in risks["evaluations"]:
        section = "위험 · " + result["label"]
        for key in (
            "rule_id",
            "version",
            "status",
            "quality",
            "reason",
            "validation_status",
            "parameters",
            "evidence",
        ):
            add(section, LABELS[key], result[key])
    for name in ("analysis", "backtest"):
        summary = report["snapshot"][name]
        section = "최근 상관분석" if name == "analysis" else "최근 백테스트"
        if summary is None:
            add(section, "결과", None)
        else:
            for key, value in summary.items():
                if key == "splits":
                    for split in value:
                        label = {
                            "train": "학습",
                            "validation": "검증",
                            "test": "테스트",
                        }.get(split["name"], split["name"])
                        for field, scalar in split.items():
                            add(
                                section + " · " + label,
                                LABELS.get(field, field),
                                scalar,
                            )
                else:
                    add(section, LABELS.get(key, key), value)
    return rows


def export_json(report):
    return json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False).encode(
        "utf-8"
    )


def _safe_csv(value):
    value = str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def export_csv(report):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(("section", "label", "value"))
    for row in report["rows"]:
        writer.writerow(_safe_csv(row[key]) for key in ("section", "label", "value"))
    return ("\ufeff" + stream.getvalue()).encode("utf-8")


def export_xlsx(report):
    # inlineStr keeps dates, decimals, identifiers and formula-like values as text.
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    sheet = Element("worksheet", xmlns=ns)
    view = SubElement(SubElement(sheet, "sheetViews"), "sheetView", workbookViewId="0")
    SubElement(view, "pane", ySplit="1", topLeftCell="A2", state="frozen")
    columns = SubElement(sheet, "cols")
    for index, width in enumerate((38, 30, 100), 1):
        SubElement(
            columns,
            "col",
            min=str(index),
            max=str(index),
            width=str(width),
            customWidth="1",
        )
    data = SubElement(sheet, "sheetData")
    values = [["section", "label", "value"]] + [
        [row["section"], row["label"], row["value"]] for row in report["rows"]
    ]
    for index, cells in enumerate(values, 1):
        row = SubElement(data, "row", r=str(index))
        for column, value in zip("ABC", cells):
            cell = SubElement(row, "c", r=column + str(index), t="inlineStr")
            text = SubElement(SubElement(cell, "is"), "t")
            text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            text.text = str(value)
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="ABC Report" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": tostring(
            sheet, encoding="utf-8", xml_declaration=True
        ),
    }
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, content in files.items():
            entry = zipfile.ZipInfo(path, date_time=(2000, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content)
    return stream.getvalue()
