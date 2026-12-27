"""Recalcula desde los CSV cada cifra de resultados que main.tex escribe a mano.

Cada comprobación exige además que el fragmento exacto siga en el texto: si cambian los
datos o la redacción, falla. Sin main.tex (no está en el repositorio público) solo
compara las cifras citadas con los datos. Las tablas no hacen falta: las genera make_paper_assets.py.
"""

import os
import re

import make_paper_assets as mp
from analyze_metrics import summarize

L = {(r, k, p, v): mp.limits(mp.rows_of("limits.csv"), r, k, p, v)
     for r in mp.ROUTES for k in ("outage", "period") for p in ("", "ct") for v in mp.ROUTES[r][1]}


def main():
    path, tex = os.path.join(mp.PAPER, "main.tex"), None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            tex = re.sub(r"\s+", " ", f.read())
    s = {r["scenario"]: {k: float(v) for k, v in r.items() if k != "scenario"} for r in mp.rows_of("summary.csv")}
    per = mp.rows_of("per_run.csv")
    run = lambda sc, k: [float(r[k]) for r in sorted((r for r in per if r["scenario"] == sc), key=lambda r: int(r["run"]))]
    diff = lambda a, b: summarize([10 * (x - y) for x, y in zip(a, b)])
    rows = mp.rows_of("limits.csv")
    cases = mp.network_cases(rows)
    hold, comp = ([r for r in cases if r["predict"] == p] for p in ("", "ct"))
    blind = lambda r: float(r["blind_dist_m"])
    fails = lambda g: [r for r in g if r["failed"] == "1"]
    net = mp.rows_of("net_compensated.csv")
    nc = lambda sc, k: [float(r[k]) for r in net if r["scenario"] == sc]
    mean = lambda x: sum(x) / len(x)
    gain = lambda k: [L[r, k, "ct", v][0] / L[r, k, "", v][0] for r in mp.ROUTES for v in mp.ROUTES[r][1]]
    speed = lambda sw, bad: (min if bad else max)(float(r["speed"]) for r in rows if r["sweep"] == sw and (r["failed"] == "1") == bad)
    first = [blind(r) for r in fails(hold) if r["sweep"] in ("outage", "s_outage")
             and float(r["outage"]) == L[r["route"], "outage", "", float(r["speed"])][1]]
    ex = {p: mp.ls.verdict(mp.ls.read(mp.ls.log_of((*mp.EXAMPLE, p or None, "s"))))["max_cm"] for p in ("", "ct")}
    f0, f9 = s["f0"], s["f9"]
    d, dc = diff(run("f9", "rms_cm"), run("f0", "rms_cm")), diff(nc("f9", "ct_rms_cm"), nc("f9", "base_rms_cm"))
    rob = mp.rows_of("robustness.csv")
    num = {"sigma", "clock", "period", "outage"}
    sel = lambda **q: [r for r in rob if all((float(r[k]) if k in num else r[k]) == v for k, v in q.items())]
    nf = lambda **q: f"{len(fails(sel(**q)))} of {len(sel(**q))}"
    top = lambda **q: max(float(r["max_cm"]) for r in sel(**q))
    N = {(ro, p, sg): mp.noise_limits(rob, ro, p, sg) for ro in "us" for p in ("", "ct") for sg in (0.0, 0.01)}
    P = {(ro, p): mp.noise_limits(rob, ro, p, 0.01, "period", "period_noise")[0] for ro in "us" for p in ("", "ct")}
    ng = lambda ro, sg: N[ro, "ct", sg][0] / N[ro, "", sg][0]
    # Pico de edad con el canal impuesto: corte o periodo, más un periodo nominal y la latencia de 2 ms
    rblind = lambda r: {"u": 0.6, "s": 0.45}[r["route"]] * (float(r["period"]) + float(r["outage"]) + 0.002)
    noisy = lambda p: min(rblind(r) for r in fails(rob) if r["predict"] == p and float(r["sigma"]) == 0.01
                          and float(r["outage"]) + float(r["period"]) > 0.02 and (r["estimator"] == "fit" or r["sweep"] == "period_noise"))
    clock_fail = {float(r["clock"]) for r in fails(sel(sweep="clock"))}
    near = [r for r in sel(sweep="clock", outage=0.0) if abs(float(r["clock"])) <= 0.1]
    both_ok = max(float(r["outage"]) for r in sel(sweep="both") if float(r["outage"]) < min(float(q["outage"]) for q in fails(sel(sweep="both"))))
    assert clock_fail == {-0.2} and any("contacto" in r["why"] for r in sel(sweep="chord_noise", sigma=0.01, predict="ct"))
    assert max(float(r["max_cm"]) for r in near) < 15
    assert nf(sweep="fit_nominal", sigma=0.02, predict="ct") == nf(sweep="fit_nominal", sigma=0.02, predict="")
    checks = [
        ("A further 561 cases", f"A further {len(rob)} cases"),
        ("raise the peak error to \\SI{38}{cm} even with zero-order hold", f"raise the peak error to \\SI{{{top(sweep='chord_noise', predict='', sigma=0.002, outage=0.0):.0f}}}{{cm}} even with zero-order hold"),
        ("then fails in 3 of 5 runs", f"then fails in {nf(sweep='chord_noise', predict='', sigma=0.002, outage=0.6)} runs"),
        ("fails in 1 of 5 runs with \\SI{2}{mm} and in 4 of 5 with", f"fails in {nf(sweep='chord_noise', predict='ct', sigma=0.002)} runs with \\SI{{2}}{{mm}} and in {nf(sweep='chord_noise', predict='ct', sigma=0.005)} with"),
        ("is \\SI{18}{cm} without noise and \\SI{19}{cm} with", f"is \\SI{{{top(sweep='fit_nominal', sigma=0.0):.0f}}}{{cm}} without noise and \\SI{{{top(sweep='fit_nominal', sigma=0.01):.0f}}}{{cm}} with"),
        ("from 1.0 to \\SI{0.80}{s} on the U route and from 1.7 to \\SI{1.30}{s} on the S", f"from {N['u', 'ct', 0.0][0]:.1f} to \\SI{{{N['u', 'ct', 0.01][0]:.2f}}}{{s}} on the U route and from {N['s', 'ct', 0.0][0]:.1f} to \\SI{{{N['s', 'ct', 0.01][0]:.2f}}}{{s}} on the S"),
        ("falls from 1.8 and 2.1 to 1.6 on both", f"falls from {ng('u', 0.0):.1f} and {ng('s', 0.0):.1f} to {'/'.join(sorted({f'{ng(x, 0.01):.1f}' for x in 'us'}))} on both"),
        ("unchanged, at \\SI{0.45}{s} on the U route and \\SI{0.7}{s} on the S", f"unchanged, at \\SI{{{P['u', '']:.2f}}}{{s}} on the U route and \\SI{{{P['s', '']:.1f}}}{{s}} on the S"),
        ("from 0.8 to \\SI{0.7}{s} and from 1.1 to \\SI{0.9}{s}", f"from {L['u', 'period', 'ct', 0.6][0]:.1f} to \\SI{{{P['u', 'ct']:.1f}}}{{s}} and from {L['s', 'period', 'ct', 0.45][0]:.1f} to \\SI{{{P['s', 'ct']:.1f}}}{{s}}"),
        ("period is then 1.6 and 1.3", f"period is then {P['u', 'ct'] / P['u', '']:.1f} and {P['s', 'ct'] / P['s', '']:.1f}"),
        ("fails with noise is \\SI{0.301}{m}", f"fails with noise is \\SI{{{noisy(''):.3f}}}{{m}}"),
        ("first failure occurs at \\SI{0.451}{m}", f"first failure occurs at \\SI{{{noisy('ct'):.3f}}}{{m}}"),
        ("fails in 1 of 3 starting points", f"fails in {nf(sweep='clock', route='u', clock=-0.2, outage=1.1)} starting points"),
        ("without blackouts to \\SI{25}{cm}", f"without blackouts to \\SI{{{top(sweep='clock', clock=0.2, outage=0.0):.0f}}}{{cm}}"),
        ("as the noise alone, \\SI{0.80}{s}", f"as the noise alone, \\SI{{{both_ok:.2f}}}{{s}}"),
        ("of noise, 2 of 5 runs fail", f"of noise, {nf(sweep='fit_nominal', sigma=0.02, predict='ct')} runs fail"),
        (f"from 2.06 to \\SI{{22.85}}{{ms}}", f"from {f0['e2e_ms']:.2f} to \\SI{{{f9['e2e_ms']:.2f}}}{{ms}}"),
        ("from 4.4 to \\SI{92}{ms}", f"from {f0['p99_ms']:.1f} to \\SI{{{f9['p99_ms']:.0f}}}{{ms}}"),
        ("the peak AoI from 16 to \\SI{172}{ms}", f"the peak AoI from {f0['peak_aoi_ms']:.0f} to \\SI{{{f9['peak_aoi_ms']:.0f}}}{{ms}}"),
        ("rises from 4.66 to \\SI{5.00}{cm}", f"rises from {f0['rms_cm']:.2f} to \\SI{{{f9['rms_cm']:.2f}}}{{cm}}"),
        ("$3.4\\pm\\SI{0.2}{mm}$", f"${d[0]:.1f}\\pm\\SI{{{d[1]:.1f}}}{{mm}}$"),
        ("closer than \\SI{0.94}{m}", f"closer than \\SI{{{min(float(r['min_dist_m']) for r in per):.2f}}}{{m}}"),
        ("runs of $f_9$ was \\SI{207}{ms}", f"runs of $f_9$ was \\SI{{{max(run('f9', 'peak_aoi_ms')):.0f}}}{{ms}}"),
        ("corresponds to \\SI{0.12}{m}", f"corresponds to \\SI{{{0.0006 * max(run('f9', 'peak_aoi_ms')):.2f}}}{{m}}"),
        ("latency at \\SI{1.22}{ms}", f"latency at \\SI{{{s['f9_edca']['e2e_ms']:.2f}}}{{ms}}"),
        ("loses 7.3\\% of", f"loses {s['f9_udp']['lost_pct']:.1f}\\% of"),
        ("jitter at $f_0$ is \\SI{0.22}{ms}", f"jitter at $f_0$ is \\SI{{{f0['jitter_ms']:.2f}}}{{ms}}"),
        ("improves the formation by \\SI{3.5}{mm}", f"improves the formation by \\SI{{{10 * (f9['rms_cm'] - s['f9_edca']['rms_cm']):.1f}}}{{mm}}"),
        ("up to \\SI{0.70}{m/s} and fails at \\SI{0.72}{m/s}", f"up to \\SI{{{speed('speed', 0):.2f}}}{{m/s}} and fails at \\SI{{{speed('speed', 1):.2f}}}{{m/s}}"),
        ("are 0.62 and \\SI{0.65}{m/s}", f"are {speed('s_speed', 0):.2f} and \\SI{{{speed('s_speed', 1):.2f}}}{{m/s}}"),
        ("in 21 of its 329 cases", f"in {sum('contacto' in r['why'] for r in hold)} of its {len(hold)} cases"),
        ("blackouts of up to \\SI{0.60}{s} and update periods of up to \\SI{0.45}{s}", f"blackouts of up to \\SI{{{L['u', 'outage', '', 0.6][0]:.2f}}}{{s}} and update periods of up to \\SI{{{L['u', 'period', '', 0.6][0]:.2f}}}{{s}}"),
        ("blackout grows by a factor of 1.8 to 2.6 and the tolerated period by 1.4 to 1.8", f"blackout grows by a factor of {min(gain('outage')):.1f} to {max(gain('outage')):.1f} and the tolerated period by {min(gain('period')):.1f} to {max(gain('period')):.1f}"),
        ("deviates by \\SI{80}{cm}; with compensation the error stays at \\SI{13}{cm}", f"deviates by \\SI{{{ex['']:.0f}}}{{cm}}; with compensation the error stays at \\SI{{{ex['ct']:.0f}}}{{cm}}"),
        ("from 4.66 to \\SI{4.25}{cm} at $f_0$ and from 5.00 to \\SI{4.31}{cm} at $f_9$", f"from {mean(nc('f0', 'base_rms_cm')):.2f} to \\SI{{{mean(nc('f0', 'ct_rms_cm')):.2f}}}{{cm}} at $f_0$ and from {mean(nc('f9', 'base_rms_cm')):.2f} to \\SI{{{mean(nc('f9', 'ct_rms_cm')):.2f}}}{{cm}} at $f_9$"),
        ("$6.9\\pm\\SI{0.2}{mm}$", f"${-dc[0]:.1f}\\pm\\SI{{{dc[1]:.1f}}}{{mm}}$"),
        ("becomes \\SI{0.6}{mm}", f"becomes \\SI{{{diff(nc('f9', 'ct_rms_cm'), nc('f0', 'ct_rms_cm'))[0]:.1f}}}{{mm}}"),
        ("gathers the 641 network", f"gathers the {len(cases)} network"),
        ("none of the 76 cases", f"none of the {sum(blind(r) < 0.3 for r in hold)} cases"),
        ("none of the 137 cases", f"none of the {sum(blind(r) < 0.5 for r in comp)} cases"),
        ("occurs at \\SI{0.301}{m}", f"occurs at \\SI{{{min(map(blind, fails(hold))):.3f}}}{{m}}"),
        ("occurs at \\SI{0.501}{m}", f"occurs at \\SI{{{min(map(blind, fails(comp))):.3f}}}{{m}}"),
        ("134 cases with zero-order hold and 136 with", f"{sum(blind(r) >= 0.3 and r['failed'] == '0' for r in hold)} cases with zero-order hold and {sum(blind(r) >= 0.5 and r['failed'] == '0' for r in comp)} with"),
        ("occur at 0.38 to \\SI{0.41}{m}", f"occur at {min(first):.2f} to \\SI{{{max(first):.2f}}}{{m}}"),
        ("Ten cases with zero-order hold exceed", {10: "Ten"}.get(sum(float(r["max_cm"]) > 150 for r in hold), "?") + " cases with zero-order hold exceed"),
        ("as close as \\SI{0.50}{m}", f"as close as \\SI{{{min(float(r['min_dist_m']) for r in comp if r['failed'] == '0'):.2f}}}{{m}}"),
        ("divides the latency at $f_9$ by almost 19", f"divides the latency at $f_9$ by almost {-(-f9['e2e_ms'] // s['f9_edca']['e2e_ms']):.0f}"),
    ]
    bad = [(w, g, tex is None or w in tex) for w, g in checks if w != g or (tex is not None and w not in tex)]
    first_why = {r["why"] for r in rows for (ro, k, p, v), (_, b) in L.items()
                 if r["route"] == ro and r["predict"] == p and float(r["speed"]) == v and r["failed"] == "1" and float(r[k]) == b
                 and k in r["sweep"]}
    print("primeros fallos:", first_why)
    for b in bad:
        print("MAL texto=%r datos=%r en_texto=%s" % b)
    print(f"{len(checks) - len(bad)}/{len(checks)} cifras correctas")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
