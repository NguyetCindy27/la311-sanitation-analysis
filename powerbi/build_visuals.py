import json
import re
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "la311-sanitation.Report" / "definition"
MODEL = ROOT / "la311-sanitation.SemanticModel" / "definition"
PAGES = {"overview": "927ac169f5a21ba0e13a", "districts": "7b3ac174aa831dc6328a", "operations": "11a768c008d59a913f2a"}
VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.15.0/schema.json"
PG = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
NAVY = "#1F3864"
MUTED = "#595959"
DUMP = "Illegal Dumping Pickup"
MAIN = ["Call", "Mobile App", "Self Service"]


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def s(text):
    return lit("'" + text.replace("'", "''") + "'")


def measure(name):
    return {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}, "queryRef": f"_Measures.{name}", "nativeQueryRef": name}


def column(table, name):
    return {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}, "queryRef": f"{table}.{name}", "nativeQueryRef": name}


def title(text):
    return {
        "title": [{"properties": {"show": lit("true"), "text": s(text), "fontSize": lit("14D"), "fontColor": {"solid": {"color": lit(f"'{NAVY}'")}}}}],
        "subTitle": [{"properties": {"show": lit("false")}}],
        "border": [{"properties": {"show": lit("false")}}],
    }


def container(name, x, y, w, h, z, visual):
    return {"$schema": VC, "name": name, "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}, "visual": visual}


def textbox(name, x, y, w, h, z, text, size, bold, color):
    style = {"fontFamily": "Segoe UI", "fontSize": f"{size}pt", "color": color}
    if bold:
        style["fontWeight"] = "bold"
    return container(name, x, y, w, h, z, {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [{"value": text, "textStyle": style}]}]}}]},
        "visualContainerObjects": {"background": [{"properties": {"show": lit("false")}}], "border": [{"properties": {"show": lit("false")}}]},
        "drillFilterOtherVisuals": True,
    })


def card(name, x, y, w, h, z, m, label):
    return container(name, x, y, w, h, z, {
        "visualType": "card",
        "query": {"queryState": {"Values": {"projections": [measure(m)]}}},
        "objects": {
            "labels": [{"properties": {"color": {"solid": {"color": lit(f"'{NAVY}'")}}, "fontSize": lit("32D"), "labelDisplayUnits": lit("1D")}}],
            "categoryLabels": [{"properties": {"show": lit("false")}}],
        },
        "visualContainerObjects": title(label),
        "drillFilterOtherVisuals": True,
    })


def chart(name, kind, x, y, w, h, z, category, values, chart_title, sort_by=None, desc=True, series=None, labels=True, filters=None):
    state = {"Category": {"projections": [category]}, "Y": {"projections": values}}
    if series:
        state["Series"] = {"projections": [series]}
    query = {"queryState": state}
    if sort_by:
        query["sortDefinition"] = {"sort": [{"field": sort_by["field"], "direction": "Descending" if desc else "Ascending"}], "isDefaultSort": True}
    objects = {"labels": [{"properties": {"show": lit("true" if labels else "false")}}]}
    if kind in ("clusteredBarChart", "clusteredColumnChart") and not series:
        objects["dataPoint"] = [{"properties": {"fill": {"solid": {"color": lit(f"'{NAVY}'")}}}}]
    c = container(name, x, y, w, h, z, {
        "visualType": kind,
        "query": query,
        "objects": objects,
        "visualContainerObjects": title(chart_title),
        "drillFilterOtherVisuals": True,
    })
    if filters:
        c["filterConfig"] = {"filters": filters}
    return c


def table(name, x, y, w, h, z, fields, chart_title, sort_by):
    return container(name, x, y, w, h, z, {
        "visualType": "tableEx",
        "query": {"queryState": {"Values": {"projections": fields}}, "sortDefinition": {"sort": [{"field": sort_by["field"], "direction": "Descending"}], "isDefaultSort": True}},
        "visualContainerObjects": title(chart_title),
        "drillFilterOtherVisuals": True,
    })


def slicer(name, x, y, w, h, z, col, label):
    return container(name, x, y, w, h, z, {
        "visualType": "slicer",
        "query": {"queryState": {"Values": {"projections": [col]}}},
        "objects": {"data": [{"properties": {"mode": s("Dropdown")}}], "header": [{"properties": {"show": lit("false")}}]},
        "visualContainerObjects": title(label),
        "drillFilterOtherVisuals": True,
    })


def in_filter(name, table_name, prop, values, negate=False):
    cond = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}], "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in values]}}
    if negate:
        cond = {"Not": {"Expression": cond}}
    return {
        "name": name,
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table_name}}, "Property": prop}},
        "type": "Categorical",
        "filter": {"Version": 2, "From": [{"Name": "t", "Entity": table_name, "Type": 0}], "Where": [{"Condition": cond}]},
        "howCreated": "User",
    }


def type_filter(name, table_name):
    return {
        "name": name,
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table_name}}, "Property": "RequestType"}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "t", "Entity": table_name, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": "RequestType"}}], "Values": [[{"Literal": {"Value": f"'{DUMP}'"}}]]}}}],
        },
        "howCreated": "User",
    }


def write_page(key, display, visuals, filters=None, interactions=None):
    pid = PAGES[key]
    pdir = REPORT / "pages" / pid
    vdir = pdir / "visuals"
    vdir.mkdir(parents=True, exist_ok=True)
    keep = {v["name"] for v in visuals}
    old = ROOT / "_backup_truoc_visual" / "old_visuals"
    old.mkdir(parents=True, exist_ok=True)
    for d in vdir.iterdir():
        if d.is_dir() and d.name not in keep:
            d.rename(old / f"{pid}_{d.name}")
    page = {"$schema": PG, "name": pid, "displayName": display, "displayOption": "FitToPage", "height": 1080, "width": 1920}
    if filters:
        page["filterConfig"] = {"filters": filters}
    if interactions:
        page["visualInteractions"] = interactions
    (pdir / "page.json").write_text(json.dumps(page, indent=2), encoding="utf-8")
    for v in visuals:
        d = vdir / v["name"]
        d.mkdir(exist_ok=True)
        (d / "visual.json").write_text(json.dumps(v, indent=2), encoding="utf-8")


def fix_model():
    mpath = MODEL / "tables" / "_Measures.tmdl"
    text = mpath.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for m in ("'Total Requests' = COUNTROWS ( Requests )", "Unresolved = CALCULATE ( COUNTROWS ( Requests ), Requests[IsUnresolved] = 1 )", "'Weekly Intake' = SUM(Weekly[Intake])", "'Weekly Closed' = SUM( Weekly[Closed])", "'Open Backlog' = SUM( Weekly[OpenBacklog])", "'Net Weekly Change' = [Weekly Intake] - [Weekly Closed]"):
        text = text.replace(m + "\n\t\tformatString: 0\n", m + "\n\t\tformatString: #,0\n")
    text = text.replace("measure '% Unresolved' = DIVIDE( [Total Requests], [Unresolved])", "measure '% Unresolved' = DIVIDE ( [Unresolved], [Total Requests] )")
    text = re.sub(
        r"(measure 'Pending Share of Unresolved' =.*?lineageTag: [0-9a-f\-]+\n)\n\t\tannotation PBI_FormatHint = \{\"isGeneralNumber\":true\}\n",
        lambda m: m.group(1).replace("\t\tlineageTag", "\t\tformatString: 0.0%;-0.0%;0.0%\n\t\tlineageTag"),
        text,
        flags=re.S,
    )
    mpath.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def main():
    fix_model()
    rt_req = column("Requests", "RequestType")
    rt_week = column("Weekly", "RequestType")
    pct = measure("% Unresolved")

    ov_slicer = slicer("ovSlicer", 1500, 24, 380, 96, 2, column("Requests", "RequestType"), "Request type")
    ov_bar = chart("ovUnresolvedByType", "clusteredBarChart", 1160, 330, 720, 710, 8, rt_req, [measure("% Unresolved")], "% unresolved by request type (all types)", sort_by=pct)
    overview = [
        textbox("ovTitle", 40, 16, 1420, 64, 0, "Illegal dumping is the request type that gets stuck", 24, True, NAVY),
        textbox("ovSub", 40, 84, 1420, 44, 1, "Los Angeles 311 sanitation requests, 2024. Pick a request type to update the cards; check: Illegal Dumping Pickup = 114,263 requests, 5.5% unresolved, 2.24 median days.", 11, False, MUTED),
        ov_slicer,
        card("ovTotal", 40, 150, 445, 150, 3, "Total Requests", "Requests"),
        card("ovPct", 505, 150, 445, 150, 4, "% Unresolved", "% still open or pending"),
        card("ovMedian", 970, 150, 445, 150, 5, "Median Days to Close", "Median days to close"),
        card("ovFast", 1435, 150, 445, 150, 6, "% Closed within 3 Days", "% closed within 3 days"),
        chart("ovBacklog", "lineChart", 40, 330, 1100, 710, 7, column("Weekly", "WeekStart"), [measure("Open Backlog")], "Illegal dumping: open backlog climbs from 901 to 7,587 in 2024", labels=False, filters=[in_filter("vfBacklogType", "Weekly", "RequestType", [DUMP])]),
        ov_bar,
    ]
    write_page("overview", "Overview", overview, interactions=[{"source": "ovSlicer", "target": "ovUnresolvedByType", "type": "NoFilter"}, {"source": "ovSlicer", "target": "ovBacklog", "type": "NoFilter"}])

    district = column("Requests", "CouncilDistrict")
    districts = [
        textbox("dsTitle", 40, 16, 1840, 64, 0, "District 3 leaves 12.4% of dumping reports unresolved", 24, True, NAVY),
        textbox("dsSub", 40, 84, 1840, 44, 1, "Illegal Dumping Pickup only (page filter; 12 requests with unknown district excluded). Unresolved = still Open or Pending at the end of 2024. Lowest: CD 2 at 2.6%.", 11, False, MUTED),
        chart("dsBar", "clusteredBarChart", 40, 150, 900, 890, 2, district, [pct], "% unresolved by council district", sort_by=pct),
        table("dsTable", 960, 150, 920, 890, 3, [district, measure("Total Requests"), measure("Unresolved"), pct, measure("Median Days to Close")], "District detail", sort_by=pct),
    ]
    write_page("districts", "Districts", districts, filters=[type_filter("pfDistrictType", "Requests"), in_filter("pfNoUnknown", "Requests", "CouncilDistrict", ["Unknown"], negate=True)])

    channel = column("Requests", "Channel")
    operations = [
        textbox("opTitle", 40, 16, 1840, 64, 0, "Weekend dumping lands on Monday; phone reports wait longer", 24, True, NAVY),
        textbox("opSub", 40, 84, 1840, 44, 1, "Illegal Dumping Pickup only (page filter). Monday carries 19.9% of weekly requests; calls are 51.9% of requests and take 2.82 median days to close vs 2.06 for the mobile app. Channel charts show the 3 main channels (97% of requests).", 11, False, MUTED),
        chart("opWeekday", "clusteredColumnChart", 40, 150, 900, 430, 2, column("Requests", "Weekday"), [measure("Total Requests")], "Requests by weekday", sort_by=column("Requests", "Weekday"), desc=False),
        chart("opIntake", "lineChart", 960, 150, 920, 430, 3, column("Weekly", "WeekStart"), [measure("Weekly Intake"), measure("Weekly Closed")], "Weekly intake vs closed", labels=False),
        chart("opShare", "clusteredBarChart", 40, 600, 900, 440, 4, channel, [measure("% of Requests")], "Share of requests: main channels", sort_by=measure("% of Requests"), filters=[in_filter("vfShareCh", "Requests", "Channel", MAIN)]),
        chart("opDays", "clusteredBarChart", 960, 600, 920, 440, 5, channel, [measure("Median Days to Close")], "Median days to close: main channels", sort_by=measure("Median Days to Close"), filters=[in_filter("vfDaysCh", "Requests", "Channel", MAIN)]),
    ]
    write_page("operations", "Operations", operations, filters=[type_filter("pfOpsType", "Requests"), type_filter("pfOpsWeekly", "Weekly")])
    print("ok")


if __name__ == "__main__":
    main()
