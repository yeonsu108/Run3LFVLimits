#!/usr/bin/env python3
"""
Read-only diagnostic tool for Run 3 Combine shape systematics and official BTV SF JSONs.

Checks:
  1. JME systematics (`jes*`, `jer`, `metUnclust`): flags missing/zero/one-sided templates,
     same-direction Up/Down fluctuations (fake Combine constraints), strong asymmetries,
     forward-jet bulk leakage (`jesEC2`, `jesHF`), and prints bin-by-bin Up/Nom & Dn/Nom tables.
  2. TES & TauID-TES systematics (`*_tes`, `tauidjetSystTES*`): checks one-sided/same-side
     shapes across all 5 eras and bin-by-bin profiles.
  3. b-tagging SF systematics (`btagSFbc_*`, `btagSFlight_*`):
     (a) evaluates official POG `btagging.json.gz` `central`, `corr`, `uncorr` uncertainties
         across 2022..2024 in pure Python (no ROOT required);
     (b) compares per-era `shapes_DNN_*.root` template variations across `tt`, `singleTop`,
         `other`, and `total_bkg`.
  4. Theory modeling (`hdamp`, `tune`, scales, PS, `pdfalphas`) & per-era bin-by-bin MC stat
     errors (e.g. `2022EE_bin5` vs `2024_bin5`).
"""

import argparse
import gzip
import json
import math
import os
import re
import sys

ALL_YEARS = ["2022", "2022EE", "2023", "2023BPix", "2024"]
ALL_SIGNALS = ["st_lfv_cs", "st_lfv_ct", "st_lfv_cv", "st_lfv_us", "st_lfv_ut", "st_lfv_uv"]
ALL_GROUPS = ["jme", "tes", "btag", "theory"]
BKG_PROCS = ["tt", "singleTop", "other"]

ERA_TO_BTV_DIR = {
    "2022": ("2022_Summer22", "particleNet_comb"),
    "2022EE": ("2022_Summer22EE", "particleNet_comb"),
    "2023": ("2023_Summer23", "particleNet_comb"),
    "2023BPix": ("2023_Summer23BPix", "particleNet_comb"),
    "2024": ("2024_Summer24", "UParTAK4_comb"),
}

FOCUS_RE = re.compile(
    r"(jesEC2|jesHF|jesRelativeSample|jesAbsolute|_tes$|^tes$|_metUnclust$|^metUnclust$|"
    r"tauidjetSystTESdm1|btagSFbc_|^hdamp$|^tune$)"
)


def fail(msg, code=1):
    """Print an [ERROR] message detectable by scripts/checkerror.py and exit."""
    print(f"[ERROR] {msg}")
    sys.exit(code)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Diagnose JME, TES, b-tag SF, theory shapes and BTV JSON uncertainties for Run 3 Combine inputs."
    )
    parser.add_argument(
        "--prefix", default="",
        help="Datacard directory prefix (resolves <prefix>_<era> for each era in --years)",
    )
    parser.add_argument("-p22", "--path22", dest="path_22", default="", help="Path to 2022 datacard folder")
    parser.add_argument("-p22EE", "--path22EE", dest="path_22EE", default="", help="Path to 2022EE datacard folder")
    parser.add_argument("-p23", "--path23", dest="path_23", default="", help="Path to 2023 datacard folder")
    parser.add_argument("-p23BPix", "--path23BPix", dest="path_23BPix", default="", help="Path to 2023BPix datacard folder")
    parser.add_argument("-p24", "--path24", dest="path_24", default="", help="Path to 2024 datacard folder")
    parser.add_argument(
        "-Y", "--years", nargs="+", default=list(ALL_YEARS),
        help="Eras to inspect (default: 2022 2022EE 2023 2023BPix 2024)",
    )
    parser.add_argument(
        "-S", "--signal", default="st_lfv_uv", choices=ALL_SIGNALS,
        help="Signal coupling name (default: st_lfv_uv)",
    )
    parser.add_argument(
        "-G", "--groups", nargs="+", default=["all"], choices=["all"] + ALL_GROUPS,
        help="Systematic groups to report: all, jme, tes, btag, theory (default: all)",
    )
    parser.add_argument(
        "--processes", nargs="+", default=list(BKG_PROCS),
        help="Background processes to inspect (default: tt singleTop other)",
    )
    parser.add_argument(
        "--no-signal", action="store_true", default=False,
        help="Do not include the signal process in per-process checks",
    )
    parser.add_argument(
        "--syst-regex", default="",
        help="Optional regex to match additional specific systematics",
    )
    parser.add_argument(
        "--btv-json-only", action="store_true", default=False,
        help="Only run the pure-Python BTV btagging.json.gz POG SF comparison (no ROOT required)",
    )
    parser.add_argument(
        "--no-btv-json", action="store_true", default=False,
        help="Skip the BTV btagging.json.gz POG SF comparison",
    )
    parser.add_argument(
        "--detail-all", action="store_true", default=False,
        help="Print full bin-by-bin tables for every matched systematic (not only flagged/focus ones)",
    )
    return parser.parse_args(argv)


def resolve_era_dirs(args):
    """Build {era: dir_path} from -p* overrides and/or --prefix."""
    explicit = {
        "2022": args.path_22,
        "2022EE": args.path_22EE,
        "2023": args.path_23,
        "2023BPix": args.path_23BPix,
        "2024": args.path_24,
    }
    era_dirs = {}
    for era in args.years:
        if era in explicit and explicit[era]:
            era_dirs[era] = explicit[era]
        elif args.prefix:
            era_dirs[era] = f"{args.prefix.rstrip('/')}_{era}"
        else:
            fail(
                f"No datacard directory specified for era='{era}'. "
                f"Provide --prefix <datacardPrefix> or explicit -p{era} (or use --btv-json-only)."
            )
    return era_dirs


def resolve_shape_file(era_dir, era, signal):
    """Locate shapes_DNN_<signal>.root (or CombineHarvester *_shapes.root) in era_dir."""
    candidates = [
        os.path.join(era_dir, f"shapes_DNN_{signal}.root"),
        os.path.join(era_dir, signal, f"TOP_LFV_{signal}_Discriminant_DNN_{signal}_shapes.root"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    fail(
        f"Missing shape ROOT file for era='{era}', signal='{signal}' under '{era_dir}'. "
        f"Searched: {', '.join(candidates)}"
    )


def classify_systematic(syst_name):
    """Assign a systematic name (without Up/Down) to one of jme/tes/btag/theory/other."""
    core = re.sub(r"^Y20\d\d(?:EE|BPix)?_", "", syst_name)
    if core.startswith("tauidjetSystTES") or core == "tes":
        return "tes"
    if core.startswith("jes") or core == "jer" or core == "metUnclust":
        return "jme"
    if core.startswith("btagSF") or core in ("btagcorr", "btaguncorr"):
        return "btag"
    if core in ("hdamp", "tune", "isr", "fsr", "mescale", "renscale", "facscale", "pdfalphas"):
        return "theory"
    return "other"


def analyze_variation(nom_vals, nom_errs, up_vals, dn_vals, syst_name):
    """
    Compare Up and Down bin arrays against Nominal and detect shape pathologies.
    Returns a metrics dict with total yield shifts (%), per-bin fractional shifts,
    max relative error on nominal, and list of triggered flag strings.
    """
    n = len(nom_vals)
    sum_nom = sum(nom_vals)
    sum_up = sum(up_vals) if up_vals is not None else None
    sum_dn = sum(dn_vals) if dn_vals is not None else None

    tot_up_pct = (100.0 * (sum_up - sum_nom) / sum_nom) if (sum_up is not None and sum_nom > 0.0) else None
    tot_dn_pct = (100.0 * (sum_dn - sum_nom) / sum_nom) if (sum_dn is not None and sum_nom > 0.0) else None

    flags = []
    if up_vals is None:
        flags.append("MISSING_UP")
    elif sum_nom > 0.0 and sum_up <= 0.0:
        flags.append("ZERO_UP")
    if dn_vals is None:
        flags.append("MISSING_DN")
    elif sum_nom > 0.0 and sum_dn <= 0.0:
        flags.append("ZERO_DN")

    du = []
    dd = []
    max_abs_up = 0.0
    max_abs_dn = 0.0
    same_side_bins = []
    asym_bins = []
    clipped_bins = []
    fwd_excess_bins = []
    large_shift_bins = []

    is_fwd_jes = ("jesEC2" in syst_name or "jesHF" in syst_name)
    is_smoothed = ("hdamp" in syst_name or "tune" in syst_name)

    for idx in range(n):
        v_nom = nom_vals[idx]
        if v_nom > 0.0 and up_vals is not None:
            u = (up_vals[idx] - v_nom) / v_nom
        else:
            u = 0.0
        if v_nom > 0.0 and dn_vals is not None:
            d = (dn_vals[idx] - v_nom) / v_nom
        else:
            d = 0.0
        du.append(u)
        dd.append(d)

        au, ad = abs(u), abs(d)
        max_abs_up = max(max_abs_up, au)
        max_abs_dn = max(max_abs_dn, ad)

        if v_nom <= 0.0:
            continue
        if up_vals is not None and dn_vals is not None:
            if u * d > 0.0 and min(au, ad) > 0.005:
                same_side_bins.append(idx + 1)
            if max(au, ad) > 0.01 and (min(au, ad) < 1e-6 or max(au, ad) / min(au, ad) > 3.0):
                asym_bins.append(idx + 1)
        if max(au, ad) > 0.15:
            large_shift_bins.append(idx + 1)
        if is_fwd_jes and idx < min(4, n) and max(au, ad) > 0.02:
            fwd_excess_bins.append(idx + 1)
        if is_smoothed and (abs(au - 0.2) < 1e-3 or abs(ad - 0.2) < 1e-3):
            clipped_bins.append(idx + 1)

    if up_vals is not None and sum_nom > 0.0 and max_abs_up < 1e-6:
        flags.append("IDENTICAL_UP")
    if dn_vals is not None and sum_nom > 0.0 and max_abs_dn < 1e-6:
        flags.append("IDENTICAL_DN")
    if same_side_bins:
        flags.append(f"SAME_SIDE(b{','.join(map(str, same_side_bins))})")
    if asym_bins:
        flags.append(f"STRONG_ASYM(b{','.join(map(str, asym_bins))})")
    if large_shift_bins:
        flags.append(f"LARGE_SHIFT(b{','.join(map(str, large_shift_bins))})")
    if fwd_excess_bins:
        flags.append(f"FWD_JET_EXCESS(b{','.join(map(str, fwd_excess_bins))})")
    if clipped_bins:
        flags.append(f"CLIPPED_20PCT(b{','.join(map(str, clipped_bins))})")

    return {
        "sum_nom": sum_nom,
        "tot_up_pct": tot_up_pct,
        "tot_dn_pct": tot_dn_pct,
        "du": du,
        "dd": dd,
        "max_abs": max(max_abs_up, max_abs_dn),
        "flags": flags,
    }


def build_total_bkg_variation(proc_data, syst_name):
    """
    Combine tt + singleTop + other for a given systematic inside one era.
    Processes that do not vary under `syst_name` contribute their nominal yields.
    Returns (nom_vals, nom_errs, up_vals, dn_vals, active_procs) or None if no bkg varies.
    """
    active = []
    for p in BKG_PROCS:
        if p in proc_data and syst_name in proc_data[p]["systs"]:
            active.append(p)
    if not active:
        return None

    present_bkgs = [p for p in BKG_PROCS if p in proc_data]
    if not present_bkgs:
        return None
    nbins = len(proc_data[present_bkgs[0]]["nom_vals"])
    nom_vals = [0.0] * nbins
    nom_vars = [0.0] * nbins
    up_vals = [0.0] * nbins
    dn_vals = [0.0] * nbins
    has_any_up = False
    has_any_dn = False

    for p in present_bkgs:
        pnom = proc_data[p]["nom_vals"]
        perr = proc_data[p]["nom_errs"]
        sdict = proc_data[p]["systs"].get(syst_name, {})
        pup = sdict.get("Up")
        pdn = sdict.get("Down")
        if pup is not None:
            has_any_up = True
        if pdn is not None:
            has_any_dn = True
        for i in range(nbins):
            nom_vals[i] += pnom[i]
            nom_vars[i] += perr[i] * perr[i]
            up_vals[i] += pup[i] if pup is not None else pnom[i]
            dn_vals[i] += pdn[i] if pdn is not None else pnom[i]

    nom_errs = [math.sqrt(v) for v in nom_vars]
    return (
        nom_vals,
        nom_errs,
        up_vals if has_any_up else None,
        dn_vals if has_any_dn else None,
        active,
    )


def find_btv_data_dir():
    """Locate LFVAnalyzer/data/BTV relative to this script or CWD."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.abspath(os.path.join(script_dir, "../../../../", "LFVAnalyzer", "data", "BTV")),
        os.path.abspath(os.path.join("NanoAODRun3", "LFVAnalyzer", "data", "BTV")),
        os.path.abspath(os.path.join("LFVAnalyzer", "data", "BTV")),
    ]
    for path in candidates:
        if os.path.isdir(path):
            return path
    return None


def _eval_tformula(expr, params, ctx, var_names):
    """Evaluate a ROOT TFormula expression like '[0] + [1]*log(x+19)...' safely in Python."""
    x = float(ctx[var_names[0]])
    py_expr = expr
    for idx, val in enumerate(params):
        py_expr = py_expr.replace(f"[{idx}]", f"({repr(float(val))})")
    py_expr = py_expr.replace("^", "**")
    ns = {
        "__builtins__": {},
        "x": x,
        "log": math.log,
        "exp": math.exp,
        "sqrt": math.sqrt,
        "pow": math.pow,
        "abs": abs,
    }
    return float(eval(py_expr, ns, {}))


def _eval_correction_node(node, ctx, generic_formulas=None):
    """Recursively evaluate correctionlib JSON nodes (including formularef)."""
    if isinstance(node, (int, float)):
        return float(node)
    nt = node.get("nodetype")
    if nt == "transform":
        new_ctx = dict(ctx)
        inp = node["input"]
        new_ctx[inp] = float(_eval_correction_node(node["rule"], ctx, generic_formulas))
        return _eval_correction_node(node["content"], new_ctx, generic_formulas)
    if nt == "category":
        val = ctx[node["input"]]
        for item in node["content"]:
            if item["key"] == val:
                return _eval_correction_node(item["value"], ctx, generic_formulas)
        if "default" in node and node["default"] is not None:
            return _eval_correction_node(node["default"], ctx, generic_formulas)
        raise KeyError(f"Key {val!r} not found in category '{node['input']}'")
    if nt == "binning":
        val = float(ctx[node["input"]])
        edges = node["edges"]
        if val < edges[0] or val >= edges[-1]:
            flow = node.get("flow", "error")
            if flow == "clamp":
                idx = 0 if val < edges[0] else len(edges) - 2
                return _eval_correction_node(node["content"][idx], ctx, generic_formulas)
            if isinstance(flow, (int, float, dict)):
                return _eval_correction_node(flow, ctx, generic_formulas)
            raise ValueError(f"Value {val} out of bounds {edges[0]}..{edges[-1]} for '{node['input']}'")
        for i in range(len(edges) - 1):
            if edges[i] <= val < edges[i + 1]:
                return _eval_correction_node(node["content"][i], ctx, generic_formulas)
        return _eval_correction_node(node["content"][-1], ctx, generic_formulas)
    if nt == "formula":
        return _eval_tformula(node["expression"], node.get("parameters", []), ctx, node["variables"])
    if nt == "formularef":
        if not generic_formulas:
            raise ValueError("formularef encountered without generic_formulas")
        tmpl = generic_formulas[node["index"]]
        return _eval_tformula(tmpl["expression"], node.get("parameters", []), ctx, tmpl["variables"])
    raise ValueError(f"Unsupported correctionlib nodetype: {nt!r}")


def evaluate_btv_sf_summary(years, btv_dir, pts=(40.0, 70.0, 120.0, 200.0, 350.0), abseta=0.5):
    """Evaluate central, +/-correlated, +/-uncorrelated Medium b-jet SF across Run 3 eras."""
    rows = []
    for year in years:
        if year not in ERA_TO_BTV_DIR:
            continue
        subdir, corr_name = ERA_TO_BTV_DIR[year]
        json_path = os.path.join(btv_dir, subdir, "btagging.json.gz")
        if not os.path.isfile(json_path):
            fail(f"Missing BTV JSON '{json_path}' for era='{year}'")
        with gzip.open(json_path, "rt", encoding="utf-8") as fh:
            payload = json.load(fh)
        matches = [c for c in payload.get("corrections", []) if c.get("name") == corr_name]
        if not matches:
            fail(f"Correction '{corr_name}' not found in '{json_path}'")
        corr = matches[0]
        gformulas = corr.get("generic_formulas", [])

        for pt in pts:
            vals = {}
            for syst in ("central", "up_correlated", "down_correlated", "up_uncorrelated", "down_uncorrelated"):
                ctx = {
                    "systematic": syst,
                    "working_point": "M",
                    "flavor": 5,
                    "abseta": abseta,
                    "pt": pt,
                }
                vals[syst] = _eval_correction_node(corr["data"], ctx, gformulas)
            cen = vals["central"]
            rows.append({
                "era": year,
                "corr_name": corr_name,
                "pt": pt,
                "central": cen,
                "corr_up_pct": 100.0 * (vals["up_correlated"] - cen) / cen,
                "corr_dn_pct": 100.0 * (vals["down_correlated"] - cen) / cen,
                "uncorr_up_pct": 100.0 * (vals["up_uncorrelated"] - cen) / cen,
                "uncorr_dn_pct": 100.0 * (vals["down_uncorrelated"] - cen) / cen,
            })
    return rows


def build_btv_json_section(rows):
    lines = [
        "=" * 112,
        "[Part 3A] Official BTV POG JSON Uncertainty Comparison (working_point='M', flavor=5 b-jet, |eta|=0.5)",
        "=" * 112,
        f"{'Era':<9} | {'Tagger':<16} | {'pT (GeV)':>8} | {'Central SF':>10} | {'Corr Up / Dn (%)':<20} | {'Uncorr Up / Dn (%)':<20}",
        "-" * 96,
    ]
    prev_era = None
    for r in rows:
        if prev_era is not None and r["era"] != prev_era:
            lines.append("-" * 96)
        prev_era = r["era"]
        c_str = f"{r['corr_up_pct']:+6.2f}% / {r['corr_dn_pct']:+6.2f}%"
        u_str = f"{r['uncorr_up_pct']:+6.2f}% / {r['uncorr_dn_pct']:+6.2f}%"
        lines.append(
            f"{r['era']:<9} | {r['corr_name']:<16} | {r['pt']:8.0f} | {r['central']:10.4f} | {c_str:<20} | {u_str:<20}"
        )
    lines.append("")
    return "\n".join(lines)


def read_era_shapes(ROOT, shape_file_path, era, processes):
    """Extract nominal and Up/Down systematic bin arrays from DNN directory inside shape_file_path."""
    tf = ROOT.TFile.Open(shape_file_path, "READ")
    if not tf or tf.IsZombie():
        fail(f"Failed to open shape ROOT file: '{shape_file_path}'")

    try:
        dnn_dir = tf.Get("DNN")
        if not dnn_dir:
            fail(f"Directory 'DNN' not found inside '{shape_file_path}' (era='{era}')")

        keys = [k.GetName() for k in dnn_dir.GetListOfKeys()]
        key_set = set(keys)
        proc_data = {}
        syst_re = re.compile(r"^([^_]+(?:_[^_]+)*)__(.+)(Up|Down)$")

        for proc in processes:
            if proc not in key_set:
                fail(f"Nominal histogram '{proc}' missing inside 'DNN/' of '{shape_file_path}' (era='{era}')")
            h_nom = dnn_dir.Get(proc)
            if not h_nom:
                fail(f"Failed to read nominal histogram '{proc}' from '{shape_file_path}'")
            nbins = h_nom.GetNbinsX()
            edges = [float(h_nom.GetBinLowEdge(i)) for i in range(1, nbins + 1)] + [
                float(h_nom.GetBinLowEdge(nbins) + h_nom.GetBinWidth(nbins))
            ]
            nom_vals = [float(h_nom.GetBinContent(i)) for i in range(1, nbins + 1)]
            nom_errs = [float(h_nom.GetBinError(i)) for i in range(1, nbins + 1)]

            systs = {}
            prefix = proc + "__"
            for k in keys:
                if not k.startswith(prefix):
                    continue
                tail = k[len(prefix):]
                m = re.match(r"^(.+)(Up|Down)$", tail)
                if not m:
                    continue
                sname, var_dir = m.group(1), m.group(2)
                h_var = dnn_dir.Get(k)
                if not h_var:
                    continue
                vals = [float(h_var.GetBinContent(i)) for i in range(1, nbins + 1)]
                systs.setdefault(sname, {})[var_dir] = vals

            proc_data[proc] = {
                "edges": edges,
                "nom_vals": nom_vals,
                "nom_errs": nom_errs,
                "systs": systs,
            }
        return proc_data
    finally:
        tf.Close()


def format_bin_ratio_row(era, proc, syst_name, metrics, edges):
    """Format compact single-row bin-by-bin % variation string for Up and Down."""
    nbins = len(metrics["du"])
    bin_cells = []
    for i in range(nbins):
        bin_cells.append(f"b{i}:{100.0 * metrics['du'][i]:+5.1f}/{100.0 * metrics['dd'][i]:+5.1f}%")
    tot_u = f"{metrics['tot_up_pct']:+5.2f}%" if metrics["tot_up_pct"] is not None else "  N/A "
    tot_d = f"{metrics['tot_dn_pct']:+5.2f}%" if metrics["tot_dn_pct"] is not None else "  N/A "
    flag_str = ", ".join(metrics["flags"]) if metrics["flags"] else "OK"
    return (
        f"{era:<8} | {proc:<10} | {syst_name:<38} | {tot_u}/{tot_d:<7} | "
        f"{' '.join(bin_cells)} | {flag_str}"
    )


def collect_group_records(years, all_era_data, target_group, extra_regex=None):
    """Analyze all matched systematics for `target_group` across eras, per-proc + total_bkg."""
    records = []
    for era in years:
        pdata = all_era_data[era]
        all_systs = sorted({s for pd in pdata.values() for s in pd["systs"].keys()})
        for sname in all_systs:
            grp = classify_systematic(sname)
            if grp != target_group and not (extra_regex and extra_regex.search(sname)):
                continue
            # Check synthetic total_bkg
            tb = build_total_bkg_variation(pdata, sname)
            if tb is not None:
                nom_v, nom_e, up_v, dn_v, active = tb
                edges = pdata[active[0]]["edges"]
                m = analyze_variation(nom_v, nom_e, up_v, dn_v, sname)
                records.append({
                    "era": era,
                    "proc": "total_bkg",
                    "syst": sname,
                    "edges": edges,
                    "metrics": m,
                    "is_focus": bool(FOCUS_RE.search(sname) or (extra_regex and extra_regex.search(sname))),
                })
            # Check individual processes
            for proc, pd in pdata.items():
                if sname not in pd["systs"]:
                    continue
                sdict = pd["systs"][sname]
                m = analyze_variation(pd["nom_vals"], pd["nom_errs"], sdict.get("Up"), sdict.get("Down"), sname)
                records.append({
                    "era": era,
                    "proc": proc,
                    "syst": sname,
                    "edges": pd["edges"],
                    "metrics": m,
                    "is_focus": bool(FOCUS_RE.search(sname) or (extra_regex and extra_regex.search(sname))),
                })
    return records


def build_group_report_section(section_num, title, records, detail_all=False):
    lines = [
        "=" * 112,
        f"[Section {section_num}] {title}",
        "=" * 112,
    ]
    if not records:
        lines.append("No matching systematic histograms found.")
        lines.append("")
        return "\n".join(lines), 0

    flagged = [r for r in records if r["metrics"]["flags"]]
    lines.append(f"Checked (era, process, systematic) combinations: {len(records)} | Flagged anomalies: {len(flagged)}")

    if flagged:
        lines.append("")
        lines.append("Flagged Anomalies (sorted by total_bkg first, then max bin shift):")
        lines.append(
            f"{'Era':<8} | {'Process':<10} | {'Systematic':<38} | {'TotUp/TotDn':<14} | {'Bin % Shifts (b0..bN: Up/Dn)'} | {'Flags'}"
        )
        lines.append("-" * 140)
        ordered = sorted(
            flagged,
            key=lambda r: (0 if r["proc"] == "total_bkg" else 1, -r["metrics"]["max_abs"], r["era"], r["syst"]),
        )
        for r in ordered:
            lines.append(format_bin_ratio_row(r["era"], r["proc"], r["syst"], r["metrics"], r["edges"]))
    else:
        lines.append("No shape anomalies detected for this group.")

    # Focus or full bin-by-bin table on total_bkg (and flagged processes)
    detail_rows = [
        r for r in records
        if detail_all or (r["proc"] == "total_bkg" and (r["is_focus"] or r["metrics"]["flags"]))
        or (r["proc"] in ("tt", "singleTop") and ("hdamp" in r["syst"] or "tune" in r["syst"] or r["metrics"]["flags"]))
    ]
    if detail_rows:
        lines.append("")
        lines.append("Bin-by-Bin Profile Table (Up/Dn % relative to Nominal per DNN bin b0..bN):")
        lines.append(
            f"{'Era':<8} | {'Process':<10} | {'Systematic':<38} | {'TotUp/TotDn':<14} | {'Bin % Shifts (b0..bN: Up/Dn)'} | {'Flags'}"
        )
        lines.append("-" * 140)
        seen = set()
        for r in sorted(detail_rows, key=lambda x: (x["syst"], x["era"], x["proc"])):
            k = (r["era"], r["proc"], r["syst"])
            if k in seen:
                continue
            seen.add(k)
            lines.append(format_bin_ratio_row(r["era"], r["proc"], r["syst"], r["metrics"], r["edges"]))
    lines.append("")
    return "\n".join(lines), len(flagged)


def build_mc_stat_section(years, all_era_data):
    """Print per-era yield +/- MC stat error (rel err %) per DNN bin, especially bin5."""
    lines = [
        "=" * 112,
        "[Section 4B] Per-Era Bin-by-Bin Nominal Yield & MC Statistical Uncertainty (AutoMCStats / bin5 Check)",
        "=" * 112,
    ]
    for era in years:
        pdata = all_era_data[era]
        present = [p for p in BKG_PROCS if p in pdata]
        if not present:
            continue
        nbins = len(pdata[present[0]]["nom_vals"])
        edges = pdata[present[0]]["edges"]
        lines.append(f"Era = {era} | Bins: " + ", ".join(f"b{i}[{edges[i]:g},{edges[i+1]:g}]" for i in range(nbins)))
        lines.append(f"  {'Process':<12} | " + " | ".join(f"{'b' + str(i) + ' Yield+/-Err(Rel%)':<22}" for i in range(nbins)))
        lines.append("  " + "-" * (15 + 25 * nbins))

        tot_vals = [0.0] * nbins
        tot_vars = [0.0] * nbins
        for proc in pdata:
            vals = pdata[proc]["nom_vals"]
            errs = pdata[proc]["nom_errs"]
            if proc in BKG_PROCS:
                for i in range(nbins):
                    tot_vals[i] += vals[i]
                    tot_vars[i] += errs[i] * errs[i]
            cells = []
            for i in range(nbins):
                rel = (100.0 * errs[i] / vals[i]) if vals[i] > 0.0 else 0.0
                cells.append(f"{vals[i]:7.1f}+/-{errs[i]:5.1f}({rel:4.1f}%)")
            lines.append(f"  {proc:<12} | " + " | ".join(f"{c:<22}" for c in cells))

        tot_cells = []
        for i in range(nbins):
            te = math.sqrt(tot_vars[i])
            rel = (100.0 * te / tot_vals[i]) if tot_vals[i] > 0.0 else 0.0
            tot_cells.append(f"{tot_vals[i]:7.1f}+/-{te:5.1f}({rel:4.1f}%)")
        lines.append(f"  {'total_bkg':<12} | " + " | ".join(f"{c:<22}" for c in tot_cells))
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    args = parse_args(argv)
    groups = list(ALL_GROUPS) if "all" in args.groups else args.groups
    extra_re = re.compile(args.syst_regex) if args.syst_regex else None

    if args.btv_json_only or ("btag" in groups and not args.no_btv_json):
        btv_dir = find_btv_data_dir()
        if not btv_dir:
            fail("Could not locate LFVAnalyzer/data/BTV directory for btagging.json.gz inspection.")
        btv_rows = evaluate_btv_sf_summary(args.years, btv_dir)
        btv_text = build_btv_json_section(btv_rows)
        if args.btv_json_only:
            print(btv_text)
            return
    else:
        btv_text = ""

    era_dirs = resolve_era_dirs(args)
    shape_paths = {era: resolve_shape_file(era_dirs[era], era, args.signal) for era in args.years}
    processes = list(args.processes)
    if not args.no_signal and args.signal not in processes:
        processes.append(args.signal)

    import ROOT
    ROOT.gROOT.SetBatch(True)

    all_era_data = {
        era: read_era_shapes(ROOT, shape_paths[era], era, processes)
        for era in args.years
    }

    print("=" * 112)
    print(f"Run 3 Shape Systematics Diagnostic | signal={args.signal} | groups={','.join(groups)}")
    for era in args.years:
        print(f"  [{era:<8}] {shape_paths[era]}")
    print("")

    total_flagged = 0
    if "jme" in groups:
        recs = collect_group_records(args.years, all_era_data, "jme", extra_regex=extra_re)
        txt, nf = build_group_report_section("1", "JME Systematics Audit (jes*, jer, metUnclust)", recs, args.detail_all)
        total_flagged += nf
        print(txt)

    if "tes" in groups:
        recs = collect_group_records(args.years, all_era_data, "tes", extra_regex=extra_re)
        txt, nf = build_group_report_section("2", "TES & TauID-TES Systematics Audit (*_tes, tauidjetSystTES*)", recs, args.detail_all)
        total_flagged += nf
        print(txt)

    if "btag" in groups:
        if btv_text:
            print(btv_text)
        recs = collect_group_records(args.years, all_era_data, "btag", extra_regex=extra_re)
        txt, nf = build_group_report_section("3B", "b-tagging SF Shape Audit (btagSFbc_*, btagSFlight_*)", recs, args.detail_all)
        total_flagged += nf
        print(txt)

    if "theory" in groups:
        recs = collect_group_records(args.years, all_era_data, "theory", extra_regex=extra_re)
        txt, nf = build_group_report_section("4A", "Theory Modeling Audit (hdamp, tune, scales, PS, pdfalphas)", recs, args.detail_all)
        total_flagged += nf
        print(txt)
        print(build_mc_stat_section(args.years, all_era_data))

    print("=" * 112)
    print(f"Diagnostic Summary: total flagged (era, process, systematic) anomalies = {total_flagged}")
    print("=" * 112)


if __name__ == "__main__":
    main()
