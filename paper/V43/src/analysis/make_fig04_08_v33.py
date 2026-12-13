#!/usr/bin/env python3
"""Render TEIKG Figures 4 through 8 from the archived observations.

Adapted from the authors' make_fig04_08_demo.py (4, 5),
make_fig06_08_demo_v2.py (6, 7B, 8A) and their consolidated V32 layouts.
Use the supplementary ZIP or its extracted root. No model is refitted.
Example: python make_fig04_08_v33.py --input Supplementary_Data_V43.zip --out Figures
"""
from __future__ import annotations
import io
import argparse
from zipfile import ZipFile

import json
from pathlib import Path
from typing import Dict

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.patches as mpatches
from matplotlib.path import Path as MplPath
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

mpl.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman"],
        "mathtext.fontset": "stix",
        "axes.edgecolor": "#1E293B",
        "axes.linewidth": 0.8,
        "xtick.color": "#0F172A",
        "ytick.color": "#0F172A",
        "text.color": "#0F172A",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    }
)
FS_PANEL = 11.2
FS_AXIS = 8.9
FS_TICK = 8.1
FS_VAL = 7.6
FS_SMALL = 7.2

# Unified Cross-Figure Color Grammar
C_TEIKG = "#1E40AF"
C_TEIKG_L = "#93C5FD"
C_FREQ = "#64748B"
C_FREQ_L = "#CBD5E1"
C_SHARED = "#15803D"
C_HEALTH = "#0284C7"
C_SERV = "#D97706"
C_MON = "#94A3B8"
C_GAP = "#E11D48"

ECOS = ("grassland", "cropland", "river")
ECO_NAMES = ("Grassland", "Cropland", "River")

LABELS = {
    "IND-H-002": "FVC",
    "IND-H-003": "NDVI",
    "IND-H-006": "Net primary productivity",
    "IND-H-008": "Habitat quality",
    "IND-H-009": "Patch density",
    "IND-H-011": "Largest patch index",
    "IND-H-015": "Connectivity",
    "IND-H-016": "Fragmentation",
    "IND-H-017": "Land surface temperature",
    "IND-H-030": "Ecological resilience",
    "IND-H-032": "Drought index",
    "IND-H-033": "Human activity intensity",
    "IND-H-034": "Impervious surface proportion",
    "IND-H-035": "Nighttime light intensity",
    "IND-H-036": "Population density",
    "IND-H-037": "Ecological risk",
    "IND-H-041": "Soil and water salinity",
    "IND-H-042": "Ecological flow compliance",
    "IND-S-001": "Agricultural product supply",
    "IND-S-003": "Water resource supply",
    "IND-S-004": "Water conservation",
    "IND-S-005": "Carbon storage",
    "IND-S-006": "Carbon sequestration",
    "IND-S-009": "Biodiversity maintenance",
    "IND-S-010": "Climate regulation",
    "IND-S-011": "Water purification",
    "IND-S-013": "Recreation",
    "IND-S-015": "Total ecosystem service value",
    "IND-S-016": "Value coefficient per unit area",
}


from matplotlib.font_manager import findfont
from matplotlib.text import Text
from matplotlib.transforms import Bbox

import sys

INK = "#0F172A"
EDGE = "#1E293B"
TEAL = "#0F766E"
DOM = ('health','service_physical','service_monetary')
QUOTA = (14,6,2)
HERE = Path(__file__).resolve().parent
FALLBACK = HERE.parent/'Supplementary_Data_V43.zip'
mpl.rcParams.update({"svg.fonttype":"none", "svg.hashsalt":"TEIKG-V33",
                     "pdf.compression":9, "axes.labelcolor":INK,
                     "hatch.linewidth":0.7, "xtick.major.width":0.75, "ytick.major.width":0.75,
                     "axes.unicode_minus":True, "font.size":8})
try:
    findfont('Times New Roman',fallback_to_default=False)
except ValueError:
    mpl.rcParams["font.serif"] = ["Liberation Serif", "STIXGeneral", "DejaVu Serif"]
    print("Times New Roman unavailable. Check typography before submitting.",file=sys.stderr)

def check(ok, message):
    if not ok:
        raise ValueError(message)

def load_inputs(path,tables=None):
    archive = ZipFile(path) if path.is_file() else None
    def get(member):
        if tables is not None and member.startswith('analysis/outputs/'):
            raw=(tables/Path(member).name).read_bytes()
        else:
            raw = archive.read(member) if archive else (path/member).read_bytes()
        if member.endswith('.json'):
            return json.loads(raw.decode('utf-8-sig'))
        return pd.read_csv(io.BytesIO(raw),encoding='utf-8-sig',float_precision='round_trip')
    def output(n):
        return get('analysis/outputs/'+n+'.csv')
    s = get("selection/list_memberships.csv")
    m = get("selection/baseline_matrix.csv")
    stats = get("selection/panel_values_5label.json")
    weights = get("rank_and_sensitivity/weight_draws.csv")
    dist = get("rank_and_sensitivity/rank_distribution.csv")
    obs = output("fig8_observations")
    edited = output("fig8_denominators").set_index(["scenario","scope"])["edited_claims"]
    obs.attrs["focal"] = [int(edited.loc[scenario, "three"]) for scenario in ("S1","S2")]
    check(obs.attrs["focal"] == [24, 2687], "Claims from focal ecosystems")
    ranks = output("fig8_addition_ranks")
    audit = output('fig8_audit')
    retention = output('fig8_retention')
    integ = output('integrated')
    sets = output('sel_lists')
    routes = output('reg_fig7c_crosswalk')
    if archive:
        archive.close()
    check(len(m)==472 and len(s)==132 and not s.duplicated(['ecosystem_code','entity_id','method']).any(),'List identity')
    check(not m.duplicated(['ecosystem_code','entity_id']).any(),'Candidate keys')
    check(weights.iloc[:,0].tolist()==list(range(5000)),'Weight draw indices')
    values = weights.iloc[:,1:].to_numpy()
    check(values.shape==(5000,6) and np.allclose(values.sum(axis=1),1),'Archived weights')
    mat = m.set_index(['ecosystem_code','entity_id'])
    distributions = {(a,b):v for (a,b),v in dist.groupby(['ecosystem_code','entity_id'])}
    # Distinct keys are always ecosystem and indicator, not indicator alone.
    for eco in ECOS:
        parts = {}
        ss = s[s.ecosystem_code==eco]
        for method,scenario in [('frequency','M0'),('graph','M5')]:
            sub = ss[ss.method==method]
            record = stats[eco][method]
            pooled = sets[(sets.method==scenario)&(sets.ecosystem==eco.title())]
            check(set(sub.entity_id)==set(pooled.indicator_id),scenario+' identity')
            check([sum(sub.indicator_domain==d) for d in DOM]==record['counts']==list(QUOTA),'Quotas')
            check([sum((sub.indicator_domain==d)&sub.measurable)for d in DOM]==record['measurable'],'Measurability')
            check([sum(sub.measurement_route==v)for v in ('grid','proxy','monetary','unavailable')]==record['measurement'],'Source class')
            check([sum(sub.temporal_route==v)for v in ('four_period','update','statistics','no_route')]==record['temporal'],'Time class')
            parts[method]=[set(sub[sub.indicator_domain==d].entity_id)for d in DOM]
            for row in sub.itertuples():
                a = mat.loc[eco,row.entity_id]
                if method=='graph':
                    check(a.all_mandatory_gates_pass and a.gate_status==row.gate_status,'Eligibility')
                    check(np.isclose(a.selection_merit_0_100,row.selection_merit_0_100,rtol=0,atol=1e-7),'Merit')
                    check(a.selection_class==row.selection_class,'Class')
                    dd = distributions[eco,row.entity_id]
                    k = dict(zip(DOM,[14,5,2]))[row.indicator_domain]
                    w = dd.draw_count.to_numpy()/5000.
                    r = dd['rank'].to_numpy()
                    check(np.isclose(w.sum(),1) and np.isclose(w[r<=k].sum(),row.top_k),'Top k')
                    check(np.isclose(np.sqrt(w@((r-(w@r))**2)),row.rank_sd,atol=1e-7),'Rank SD')
        ov = [len(f&g)for f,g in zip(*parts.values())]
        check(ov==stats[eco]['shared'] and sum(ov)==stats[eco]['overlap'][0],'Overlap')
        j = [c/(2*q-c)for c,q in zip(ov+[sum(ov)],list(QUOTA)+[22])]
        check(np.allclose(j,stats[eco]['jaccard']),'Jaccard')
        sub=ss[ss.method=='graph']
        pt=sub.top_k.to_numpy()
        counts = [sum(pt==0),sum((pt>0)&(pt<=.5)),sum((pt>.5)&(pt<=.8)),sum((pt>.8)&(pt<1)),sum(pt==1)]
        check(counts==stats[eco]['top_bins'],'Frequency bins')
        check(np.allclose([sub[sub.indicator_domain==d].rank_sd.mean()for d in DOM],stats[eco]['rank_sd']),'Mean rank SD')
    # Route counts and the dictionary restriction answer different questions for connectivity.
    for name,ref,scenario in [('graph','archive_teikg','M5'),('frequency','archive_frequency','M0')]:
        part = routes[routes.method==ref]
        keep = part[part.archived_nonproxy_nonmonetary==1]
        check(set(part[(part.fig7c_route=='grid')&(part.proxy_estimate==1)].indicator_id)=={'IND-H-015'},'Proxy definition')
        check(len(keep)==integ[(integ.method==scenario)&(integ.ecosystem=='Pooled')].restricted.iloc[0],'Restricted count')
        lu = {(v.ecosystem.lower(),v.indicator_id):(v.fig7c_route,v.pass95)for v in part.itertuples()}
        check(all(lu[v.ecosystem_code,v.entity_id]==(v.measurement_route,v.measurable)for v in s[s.method==name].itertuples()),'Source crosswalk')
    base = integ[integ.ecosystem=='Pooled'].set_index('method')
    aa=obs[obs.panel=='a'].set_index('item')
    check(list(aa.index)==['M'+str(i)for i in range(6)],'Method order')
    check(np.array_equal(aa[['n1','n2']].values,base.loc[aa.index,['broad','direct']].values),'Method counts')
    check((base.loc[aa.index,'places']==66).all()and(base.loc[aa.index,'targets']==34).all(),'Method denominators')
    def members(scenario):
        v=sets[sets.method==scenario]
        return set(zip(v.ecosystem,v.indicator_id))
    check(members('M5')==members('M4') and len(members('M5'))==66,'M4 vs M5')
    bb=obs[obs.panel=='b']
    for name,key in [('S1','n1'),('S2','n2')]:
        a=audit[audit.scenario==name]
        pool=a[a.eligible]
        num=[sum(a.paper_count_changed),sum(a.validation_feasibility_changed),sum(a.literature_changed),
             sum(pool.full_score_changed),sum(pool.domain_rank_changed),len(members('M5')-members(name))]
        check(num==bb[key].tolist() and [len(a)]*3+[len(pool)]*2+[len(members('M5'))]==bb.denominator.tolist(),'Perturbation matrix '+name)
    for v in retention.itertuples():
        ss=sets[(sets.method=='M5')&(sets.ecosystem==v.ecosystem)&(sets.actual_tier==v.tier)]
        if v.domain!='all':
            ss=ss[ss.domain==v.domain]
        check(len(ss)==v.original and len(set(zip(ss.ecosystem,ss.indicator_id))&members('S2'))==v.retained,'Retention')
    for r in ranks[(ranks.domain=='health')&ranks.scenario.isin(['M5','S2'])].itertuples():
        check((r.rank<=2)==r.selected==((r.ecosystem,r.indicator_id)in members(r.scenario)),'Addition cutoff')
    print('Verified 132 memberships, 472 candidate combinations, 5,000 weight vectors and Fig. 8 routes.')
    return s,m,stats,values,obs,ranks,retention


# Canvas sizes and offsets are specified in points to control printed text size.
W = 504
def canvas(height):
    return plt.figure(figsize=(W/72,height/72),dpi=144,facecolor="white")

def box(fig,left,top,width,height):
    h=fig.get_figheight()*72
    ax=fig.add_axes([left/W,1-(top+height)/h,width/W,height/h])
    ax.spines[['top','right']].set_visible(False)
    ax.tick_params(length=3,pad=3,direction='out')
    return ax

def ft(fig,x,y,s,fs=8.0,ha='center',bold=False,col=INK,**kw):
    return fig.text(x/W,1-y/(fig.get_figheight()*72),s,ha=ha,va='center',fontsize=fs,
                    fontweight='bold' if bold else 'normal',color=col,**kw)

def tag(fig,x,y,letter):
    return ft(fig,x,y,'('+letter+')',11.6,'left',True)

def legend(fig,handles,x,y,cols,fs=7.7,gap=1.,width=1.3):
    return fig.legend(handles=handles,loc='center',bbox_to_anchor=(x/W,1-y/(72*fig.get_figheight())),
                      ncol=cols,handlelength=width,handletextpad=.5,labelspacing=.5,
                      borderaxespad=0,borderpad=0,frameon=False,fontsize=fs,columnspacing=gap)

def squares(ax,a,cmap,vmin,vmax):
    # Keep heatmap cells and color bars vector based, including in PDF.
    r,c=a.shape
    m=ax.pcolormesh(np.arange(c+1)-.5,np.arange(r+1)-.5,a,shading='flat',
                    edgecolors='face',linewidth=.15,cmap=cmap,vmin=vmin,vmax=vmax)
    ax.set(xlim=(-.5,c-.5),ylim=(r-.5,-.5))
    ax.spines[['top','right']].set_visible(True)
    return m

def save_final(fig,stem,detail=None):
    fig.canvas.draw()
    rr=fig.canvas.get_renderer()
    for e in fig.findobj(Text):
        if not (e.get_visible() and e.get_text().strip()):continue
        b=e.get_window_extent(rr)
        if b.x1-b.x0>0 and (b.x0<0 or b.y0<0 or b.x1>fig.bbox.x1+.2 or b.y1>fig.bbox.y1+.2):
            print('CHECK MARGIN',stem,e.get_text(),np.round(b.extents/2,1))
    def export(st,b=None):
        opts={'bbox_inches':b,'pad_inches':0,'dpi':600}
        if args.preview:
            fig.savefig(OUT/(st+'.png'),dpi=166)
            return
        fig.savefig(OUT/(st+'.pdf'),**opts,metadata={'Title':st.replace('_',' '),'CreationDate':None})
        fig.savefig(OUT/(st+'.svg'),**opts,metadata={'Date':None})
        fig.savefig(OUT/(st+'.png'),**opts)
    export(stem)
    if detail is not None and not args.preview:
        export('Figure_08d_rank',Bbox.from_extents(*(np.asarray(detail)/72)))
    plt.close(fig)
    print(stem,'done')


def build_fig04(selected: pd.DataFrame) -> None:
    kg = selected[selected.method == "graph"].set_index(["entity_id", "ecosystem_code"])

    fig = canvas(345)
    panels = [
        (
            "(a)",
            [
                ("header", "Health indicators (14 / ecosystem)"),
                ("heading", ("Shared health indicators (n = 12)", "#E0F2FE", C_HEALTH)),
                ("row", "IND-H-008"),
                ("row", "IND-H-009"),
                ("row", "IND-H-011"),
                ("row", "IND-H-015"),
                ("row", "IND-H-016"),
                ("row", "IND-H-017"),
                ("row", "IND-H-030"),
                ("row", "IND-H-032"),
                ("row", "IND-H-033"),
                ("row", "IND-H-035"),
                ("row", "IND-H-036"),
                ("row", "IND-H-037"),
                ("heading", ("Health additions (n = 4)", "#EDE9FE", C_TEIKG)),
                ("row", "IND-H-003"),
                ("row", "IND-H-006"),
                ("row", "IND-H-041"),
                ("row", "IND-H-042"),
            ],
        ),
        (
            "(b)",
            [
                ("header", "Service & monetary indicators (8 / ecosystem)"),
                ("heading", ("Shared physical services (n = 4)", "#FEF3C7", C_SERV)),
                ("row", "IND-S-003"),
                ("row", "IND-S-005"),
                ("row", "IND-S-009"),
                ("row", "IND-S-010"),
                ("heading", ("Physical service additions (n = 5)", "#FFEDD5", "#C2410C")),
                ("row", "IND-S-001"),
                ("row", "IND-S-004"),
                ("row", "IND-S-006"),
                ("row", "IND-S-011"),
                ("row", "IND-S-013"),
                ("heading", ("Monetary valuation (n = 2)", "#F1F5F9", "#475569")),
                ("row", "IND-S-015"),
                ("row", "IND-S-016"),
            ],
        ),
    ]

    cmap = mpl.colormaps["YlGnBu"]
    norm = mcolors.Normalize(vmin=45.0, vmax=100.0)

    max_rows = 19
    cols_x = [0., .487, .664, .836, 1.]

    for p_idx, (pletter, items) in enumerate(panels):
        ax = box(fig, 5+252*p_idx, 19, 242, 276)
        ax.set_xlim(0, 1.0)
        ax.set_ylim(0, max_rows)
        ax.axis("off")

        ft(fig,5+252*p_idx,9,pletter,11.6,"left",True)

        for r_i, (kind, payload) in enumerate(items):
            y_top = max_rows - r_i
            y_bot = y_top - 1.0
            ymid = (y_top + y_bot) / 2.0

            if kind == "header":
                ax.add_patch(mpatches.Rectangle((0, y_bot), 1.0, 1.0, facecolor="#F8FAFC", edgecolor="#334155", lw=0.7))
                for ci, word in enumerate(["Indicator", "Grassland", "Cropland", "River"]):
                    cx = (cols_x[ci] + cols_x[ci + 1]) / 2.0
                    ha = "left" if ci == 0 else "center"
                    tx = 0.025 if ci == 0 else cx
                    ax.text(tx, ymid, word, fontsize=8.1, fontweight="bold", ha=ha, va="center", color="#0F172A")
            elif kind == "heading":
                htxt, bg_col, bar_col = payload
                ax.add_patch(mpatches.Rectangle((0, y_bot), 1.0, 1.0, facecolor=bg_col, edgecolor="#CBD5E1", lw=0.5))
                ax.add_patch(mpatches.Rectangle((0, y_bot), 0.014, 1.0, facecolor=bar_col, edgecolor="none"))
                ax.text(0.028, ymid, htxt, fontsize=8.2, fontweight="bold", ha="left", va="center", color="#0F172A")
            else:
                code = payload
                stripe = "#FFFFFF" if (r_i % 2 == 0) else "#FAFBFD"
                ax.add_patch(mpatches.Rectangle((0, y_bot), 1.0, 1.0, facecolor=stripe, edgecolor="#E2E8F0", lw=0.45))
                for cx_line in cols_x[1:-1]:
                    ax.plot([cx_line, cx_line], [y_bot, y_top], color="#E2E8F0", lw=0.45)

                ax.text(0.026, ymid, LABELS[code], fontsize=8.1, ha="left", va="center", color="#0F172A")

                for ci, eco in enumerate(ECOS):
                    cx = (cols_x[ci + 1] + cols_x[ci + 2]) / 2.0
                    if (code, eco) not in kg.index:
                        # Subtle unselected dot
                        ax.scatter([cx], [ymid], s=10, color="#B8C6D7", marker=".", zorder=2)
                        continue

                    row = kg.loc[code, eco]
                    merit = float(row.selection_merit_0_100)
                    is_meas = bool(row.measurable)
                    is_cond = (row.gate_status == "PASS_CONDITIONAL")
                    col_rgba = cmap(norm(merit))

                    # Bubble size scaled by merit score (48 to 135 pt^2)
                    s_area = 48.0 + 87.0 * np.clip((merit - 45.0) / 55.0, 0.0, 1.0)

                    if is_meas:
                        # Solid filled circle = Measurable on 2025 Ningxia grid
                        ax.scatter(
                            [cx - 0.030], [ymid], s=s_area, facecolor=col_rgba,
                            edgecolor="#0F172A", linewidth=0.65, zorder=4,
                        )
                    else:
                        # Hollow ring with colored border = 2025 Observation Gap (not measurable)
                        ax.scatter(
                            [cx - 0.030], [ymid], s=s_area, facecolor="#FFFFFF",
                            edgecolor=C_GAP, linewidth=1.35, zorder=4,
                        )
                        ax.scatter([cx - 0.030], [ymid], s=10, color=C_GAP, marker="x", linewidth=0.8, zorder=5)

                    # Numeric merit score right beside glyph + asterisk if conditional
                    score_lbl = f"{merit:.0f}" + ("*" if is_cond else "")
                    ax.text(
                        cx + 0.005, ymid, score_lbl,
                        fontsize=7.7, fontweight="bold" if not is_meas else "normal",
                        color=C_GAP if not is_meas else "#1E293B",
                        ha="left", va="center", zorder=5,
                    )

        n_rows = len(items)
        ax.add_patch(mpatches.Rectangle((0, max_rows - n_rows), 1.0, n_rows, facecolor="none", edgecolor="#1E293B", lw=0.85))
        if p_idx==1:
            ax.add_patch(mpatches.Rectangle((0,0),1,3.64,facecolor="#F8FAFC",edgecolor="#94A3B8",lw=.75,clip_on=False))
            ax.scatter([.065],[3.13],s=71,facecolor=cmap(norm(88)),edgecolor=INK,lw=.65)
            ax.scatter([.065],[2.26],s=71,facecolor="white",edgecolor=C_GAP,lw=1.2)
            ax.scatter([.065],[2.26],s=9,color=C_GAP,marker='x',lw=.8)
            ax.scatter([.065],[1.39],s=10,color='#B8C6D7',marker='.')
            ax.text(.065,.52,'*',ha='center',va='center',fontsize=10,fontweight='bold')
            for k,txt in enumerate(['Measurable in Ningxia in 2025','No regional value in 2025',
                                    'Not selected for this ecosystem','Conditional eligibility']):
                ax.text(.125,3.13-.87*k,txt,fontsize=8.1,va='center',color='#981638' if k==1 else INK)
    sm=mpl.cm.ScalarMappable(norm=norm,cmap=cmap)
    cb=fig.colorbar(sm,cax=box(fig,108,305,288,8),orientation='horizontal',ticks=[45,60,75,90,100])
    cb.ax.tick_params(labelsize=8,pad=2)
    cb.solids.set_rasterized(False)
    cb.solids.set_edgecolor("face")
    cb.solids.set_linewidth(0.42)
    cb.outline.set_linewidth(.6)
    ft(fig,252,336,'Composite selection score ($M_{ik}$)',8.9,bold=True)
    check({v for _,rows in panels for k,v in rows if k=="row"}==set(kg.index.get_level_values(0)),'Displayed indicators')
    save_final(fig,"Figure_04")

def build_fig05(selected,matrix,stats):
    fig=canvas(366)
    tag(fig,5,10,"a")
    ax_a=box(fig,52,37,445,126)
    # Compute exact sub-partitions for each ecosystem
    rows_bf = []
    for eco in ECOS:
        f_ids = set(selected[(selected.ecosystem_code == eco) & (selected.method == "frequency")].entity_id)
        k_ids = set(selected[(selected.ecosystem_code == eco) & (selected.method == "graph")].entity_id)
        shared_n = len(f_ids & k_ids)
        f_only = f_ids - k_ids
        k_only = k_ids - f_ids
        m_eco = matrix[matrix.ecosystem_code == eco].set_index("entity_id")
        f_pass = sum(bool(m_eco.loc[i, "all_mandatory_gates_pass"]) for i in f_only)
        f_fail = len(f_only) - f_pass
        k_core = sum(m_eco.loc[i, "selection_class"] == "cross_type_core" for i in k_only)
        k_spec = len(k_only) - k_core
        assert shared_n + len(f_only) == 22 and shared_n + len(k_only) == 22
        rows_bf.append((eco, shared_n, f_pass, f_fail, k_core, k_spec, stats[eco]["jaccard"][-1]))

    ys = np.arange(3)[::-1]
    bh = 0.51
    for y_i, (eco, sh_n, fp_n, ff_n, kc_n, ks_n, jac_v) in zip(ys, rows_bf):
        half_sh = sh_n / 2.0
        # Center Shared block [-half_sh, +half_sh]
        ax_a.barh(y_i, sh_n, left=-half_sh, height=bh, color=C_SHARED, edgecolor="white", lw=0.8, zorder=3)
        ax_a.text(0.0, y_i, f"Shared: {sh_n}", color="white", fontsize=8.4, fontweight="bold", ha="center", va="center", zorder=4)

        # Left 1: Freq-only that PASSED TEIKG gates [-half_sh - fp_n, -half_sh]
        ax_a.barh(y_i, fp_n, left=-half_sh - fp_n, height=bh, color=C_FREQ, edgecolor="white", lw=0.8, zorder=3)
        ax_a.text(-half_sh - fp_n / 2.0, y_i, str(fp_n), color="white", fontsize=8.4, fontweight="bold", ha="center", va="center", zorder=4)

        # Left 2: Freq-only that FAILED TEIKG gates [-half_sh - fp_n - ff_n, -half_sh - fp_n]
        if ff_n > 0:
            ax_a.barh(y_i, ff_n, left=-half_sh - fp_n - ff_n, height=bh, color=C_FREQ_L, edgecolor=C_FREQ, lw=0.7, hatch="///", zorder=3)
            ax_a.text(-half_sh - fp_n - ff_n - 0.45, y_i, f"{ff_n} failed", color="#334155", fontsize=7.7, fontweight="bold", ha="right", va="center")

        # Right 1: TEIKG-only from Shared Core [+half_sh, +half_sh + kc_n]
        ax_a.barh(y_i, kc_n, left=half_sh, height=bh, color=C_TEIKG, edgecolor="white", lw=0.8, zorder=3)
        ax_a.text(half_sh + kc_n / 2.0, y_i, str(kc_n), color="white", fontsize=8.4, fontweight="bold", ha="center", va="center", zorder=4)

        # Right 2: TEIKG-only from Specific Additions
        if ks_n > 0:
            ax_a.barh(y_i, ks_n, left=half_sh + kc_n, height=bh, color=C_TEIKG_L, edgecolor=C_TEIKG, lw=0.7, zorder=3)
            ax_a.text(half_sh + kc_n + ks_n + 0.45, y_i, f"{ks_n} added", color=C_TEIKG, fontsize=7.7, fontweight="bold", ha="left", va="center")

        # Summary callout badge on far right (ample clearance past '+1 spec.')
        union_n = sh_n + fp_n + ff_n + kc_n + ks_n
        ax_a.text(19.9, y_i, f"Union = {union_n}  ($J$ = {jac_v:.3f})", fontsize=8.2, fontweight="bold", color="#0F172A", ha="left", va="center")

    ax_a.axvline(0, color="#0F172A", linestyle=":", linewidth=0.75, alpha=0.5, zorder=1)
    ax_a.set_yticks(ys)
    ax_a.set_yticklabels(ECO_NAMES, fontsize=8.6, fontweight="bold")
    ax_a.set_xlim(-21.0, 30.3)
    ax_a.set_ylim(-0.55, 2.56)
    ax_a.set_xticks(range(-15,16,5),[str(abs(i))for i in range(-15,16,5)],fontsize=7.9)
    ax_a.text(0,-.22,"←  Frequency only           Both methods           TEIKG only  →",transform=ax_a.get_xaxis_transform(),
              ha='center',va='center',fontsize=8.4,fontweight='bold')
    _,_,fp,ff,kc,ka,_=zip(*rows_bf)
    fnum=sum(fp)+sum(ff)
    knum=sum(kc)+sum(ka)
    check([sum(fp),sum(ff),sum(kc),sum(ka)]==[26,4,29,1],'Gate and tier partitions')
    legend(fig,[
        mpatches.Patch(facecolor=C_FREQ_L,edgecolor=C_FREQ,hatch='///',label=f'Frequency only, ineligible ({sum(ff)}/{fnum})'),
        mpatches.Patch(facecolor=C_FREQ,label=f'Frequency only, eligible ({sum(fp)}/{fnum})'),
        mpatches.Patch(facecolor=C_SHARED,label='Both methods'),
        mpatches.Patch(facecolor=C_TEIKG,label=f'TEIKG only, shared core ({sum(kc)}/{knum})'),
        mpatches.Patch(facecolor=C_TEIKG_L,edgecolor=C_TEIKG,label=f'TEIKG only, addition ({sum(ka)}/{knum})')
    ],264,17,3,8,1.35,1.2)
    tag(fig,5,206,'b')
    tag(fig,271,206,'c')
    ax_b=box(fig,50,221,172,116)
    mat_j=np.array([stats[eco]['jaccard'] for eco in ECOS])
    im=squares(ax_b,mat_j,'YlGnBu',0,1)
    for r_i,eco in enumerate(ECOS):
        sh=stats[eco]["shared"]
        for c_i,(sh_c,quota) in enumerate(zip(sh+[sum(sh)],[14,6,2,22])):
            val=mat_j[r_i,c_i]
            fg='white' if val>.60 else INK
            ax_b.text(c_i,r_i-.14,f'{val:.3f}',fontsize=8.6,fontweight='bold',color=fg,ha='center',va='center')
            ax_b.text(c_i,r_i+.20,f'({sh_c}/{2*quota-sh_c})',fontsize=7.9,color=fg,ha='center',va='center')
    ax_b.set_xticks(range(4),['Health\n(14)','Physical\nservice (6)','Monetary\n(2)','Overall\n(22)'],fontsize=7.8)
    ax_b.set_yticks(range(3),ECO_NAMES,fontsize=8.3,fontweight="bold")
    ax_b.tick_params(length=0,pad=4)
    cb=fig.colorbar(im,cax=box(fig,228,221,6.5,116),ticks=np.linspace(0,1,6))
    cb.ax.tick_params(labelsize=7.5,pad=2)
    cb.set_label("Jaccard similarity ($J$)",fontsize=8.2,labelpad=3)
    cb.solids.set_rasterized(False)
    cb.solids.set_edgecolor("face")
    cb.solids.set_linewidth(0.42)
    ax_c=box(fig,313,221,185,116)
    ax_c.set_xlim(-.35,23.60)
    ax_c.set_ylim(2.5,-.5)
    for r_i,eco in enumerate(ECOS):
        start=0.
        for g_tot,g_sh,col in zip(QUOTA,stats[eco]['shared'],[C_HEALTH,C_SERV,'#475569']):
            for j in range(g_tot):
                ax_c.add_patch(mpatches.FancyBboxPatch((start+.07,r_i-.218),.825,.436,
                   boxstyle='round,pad=0.001,rounding_size=.07',facecolor=col if j<g_sh else 'white',edgecolor=col,lw=.85))
                start+=.98
            start+=.70
    for ctr,s,col in [(6.9,'Health (14)',C_HEALTH),(17.0,'Service (6)','#B85C00'),(22.04,'Mon. (2)','#475569')]:
        ax_c.text(ctr,-.575,s,fontsize=7.8,ha='center',va='bottom',color=col,fontweight='bold')
    ax_c.set_xticks([])
    ax_c.set_yticks([0,1,2],ECO_NAMES,fontsize=8.3,fontweight='bold')
    ax_c.spines['bottom'].set_visible(False)
    ax_c.tick_params(length=0,pad=4)
    ft(fig,389,345,'22 places per list',8.35,bold=True)
    legend(fig,[mpatches.Patch(facecolor='#475569',label='Both methods'),mpatches.Patch(facecolor='white',edgecolor='#475569',label='Different indicators')],389,356,2,7.9,1.3,1.0)
    save_final(fig,'Figure_05')

def build_fig06(selected,weights,stats):
    fig=canvas(472)
    for x,y,l in [(5,10,'a'),(270,10,'b'),(5,218,'c'),(237,218,'d')]:
        tag(fig,x,y,l)
    ax_a=box(fig,87,23,169,136)
    labels=['Literature support','Regional transfer','Data availability','Temporal continuity',
            'Spatial scale match','Validation feasibility']
    # Smooth each archived marginal separately (Gaussian kernel, Scott bandwidth).
    grid=np.linspace(.053,.302,240)
    y=np.arange(6)[::-1]
    ax_a.axvline(1/6,color=C_GAP,lw=1,ls='--',zorder=1)
    ax_a.text(1/6+.005,5.60,'Equal weight = 1/6',fontsize=7.7,color='#BE123C',fontweight='bold')
    for j,h in enumerate(y):
        col=weights[:,j]
        bw=col.std(ddof=1)*len(col)**(-.2)
        density=np.exp(-.5*((grid[:,None]-col[None,:])/bw)**2).sum(axis=1)
        lo,hi=np.quantile(col,[.05,.95])
        ax_a.fill_between(grid,h,h+.50*density/density.max(),facecolor='#D9E9FF',edgecolor='#6282C9',lw=.65)
        ax_a.hlines(h,lo,hi,color=EDGE,lw=1.45,zorder=3)
        ax_a.scatter([col.mean()],[h],s=22,c=C_TEIKG,edgecolor='white',lw=.55,zorder=4)
        ax_a.text(.314,h+.07,f'{lo:.3f}–{hi:.3f}',ha='left',va='center',fontsize=7.4)
    ax_a.set(xlim=(.048,.435),ylim=(-.45,5.99))
    ax_a.set_yticks(y+.07,labels,fontsize=8.05)
    ax_a.set_xticks([.05,.10,.15,.20,.25,.30])
    ax_a.tick_params(axis='x',labelsize=7.6)
    ax_a.spines['bottom'].set_bounds(.048,.302)
    ax_a.set_xlabel("Criterion weight (5,000 draws)",fontsize=8.55,fontweight='bold')
    ax_b=box(fig,312,23,186,136)
    BINS_C = ["#CBD5E1", "#FDE047", "#FB923C", "#60A5FA", C_TEIKG]
    BIN_LBLS = ["$P = 0$", "$0 < P \\leq 0.5$", "$0.5 < P \\leq 0.8$", "$0.8 < P < 1$", "$P = 1$"]

    xb = np.arange(3)
    bw = 0.46
    # Pre-planned clean staggered callout offsets for River's four single-indicator bins (k=0,1,2,3)
    river_offsets = {
        0: (-0.38, 0.78, "right"),   # bottom bin (y=0.5) -> left low
        1: (0.38, 1.28, "left"),     # 2nd bin (y=1.5) -> right low
        2: (-0.38, 3.05, "right"),   # 3rd bin (y=2.5) -> left upper
        3: (0.38, 3.75, "left"),     # 4th bin (y=3.5) -> right upper
    }

    for i, eco in enumerate(ECOS):
        vals = stats[eco]["top_bins"]
        bot = 0.0
        for k, (v, col) in enumerate(zip(vals, BINS_C)):
            if v == 0:
                continue
            ax_b.bar(xb[i], v, width=bw, bottom=bot, color=col, edgecolor="white", linewidth=0.6, zorder=3)
            mid_y = bot + v / 2.0
            if eco == "river" and v == 1:
                dx, ty_call, ha_c = river_offsets[k]
                anchor_x = xb[i] + (-bw / 2.0 if dx < 0 else bw / 2.0)
                text_x = xb[i] + dx
                ax_b.plot([anchor_x, text_x + (0.03 if dx < 0 else -0.03)], [mid_y, ty_call], color="#475569", lw=0.65, zorder=4)
                ax_b.text(text_x, ty_call, "1", fontsize=7.6, fontweight="bold", color="#0F172A", ha=ha_c, va="center")
            elif v == 1:
                # Cropland has a single v=1 surrounded by 6 and 15 — plenty of room right beside or inside!
                ax_b.text(xb[i] + bw / 2.0 + 0.14, mid_y, "1", fontsize=7.6, fontweight="bold", color="#0F172A", ha="left", va="center")
                ax_b.plot([xb[i] + bw / 2.0, xb[i] + bw / 2.0 + 0.09], [mid_y, mid_y], color="#475569", lw=.6,zorder=4)
            else:
                ax_b.text(xb[i], mid_y, str(v), fontsize=7.8, fontweight="bold",
                          color="white" if k == 4 else "#0F172A", ha="center", va="center", zorder=4)
            bot += v
        ax_b.text(xb[i], bot + 0.55, str(int(bot)), fontsize=7.8, fontweight="bold", ha="center", va="bottom")

    ax_b.set_xlim(-0.54, 2.59)
    ax_b.set_ylim(0, 25.8)
    ax_b.set_yticks(range(0, 26, 5))
    ax_b.set_ylabel("Number of selected indicators", fontsize=FS_AXIS, fontweight="bold")
    ax_b.set_xticks(xb)
    ax_b.set_xticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    ax_b.tick_params(axis="y", labelsize=FS_TICK)
    ax_b.grid(axis="y", linestyle=":", lw=0.5, alpha=0.5)
    ax_b.set_axisbelow(True)
    ax_b.spines["top"].set_visible(False)
    ax_b.spines["right"].set_visible(False)
    legend(fig,[mpatches.Patch(facecolor=BINS_C[i],edgecolor='#475569',lw=.4,label=BIN_LBLS[i])for i in [4,3,2,1,0]],399,192,3,7.55,1.25,1.0)
    ax_c=box(fig,51,231,176,190)
    kg_all=selected[selected.method=='graph'].copy()
    # Separate close observations vertically while preserving every x coordinate.
    def displace(vals):
        out=np.zeros(len(vals))
        placed=[]
        for j in np.argsort(vals,kind='stable'):
            for dy in [0,.071,-.071,.142,-.142]:
                if all(((vals[j]-vals[k])/.060)**2+((dy-out[k])/.071)**2>=.98 for k in placed):
                    out[j]=dy
                    break
            placed.append(j)
        return out
    specs=[("service_physical",C_SERV,.205),("health",C_HEALTH,-.205)]
    for eco,y0 in zip(ECOS,[2,1,0]):
        for domain,col,off in specs:
            vals=kg_all[(kg_all.ecosystem_code==eco)&(kg_all.indicator_domain==domain)].rank_sd.values
            ymid=y0+off
            ax_c.scatter(vals,ymid+displace(vals),s=19,facecolor=col,alpha=.6,edgecolor='white',lw=.35,zorder=2)
            q1,q3=np.quantile(vals,[.25,.75])
            ax_c.hlines(ymid,q1,q3,color=col,lw=2,zorder=3)
            ax_c.scatter([vals.mean()],[ymid],marker='D',s=34,facecolor=col,edgecolor=INK,lw=.65,zorder=5)
            ax_c.text(max(.235 if vals.mean()<.08 else .118,vals.mean()),ymid+np.sign(off)*.185,f'μ = {vals.mean():.2f}',fontsize=7.55,
                      color='#A95500' if off>0 else '#026298',fontweight='bold',ha='center',va='center')
    ax_c.set_xlim(-.105,2.15)
    ax_c.set_ylim(-.535,2.535)
    ax_c.set_yticks([2,1,0],ECO_NAMES,fontsize=8.45,fontweight='bold')
    ax_c.set_xticks([0,.5,1.,1.5,2.])
    ax_c.set_xlabel("Standard deviation of rank",fontsize=8.85,fontweight='bold')
    ax_c.grid(axis="x",ls=':',lw=.55,color='#CBD5E1')
    legend(fig,[Line2D([],[],marker="D",lw=1.3,color=c,markeredgecolor=INK,markersize=4.8,label=s)
                for c,s in [(C_HEALTH,'Health'),(C_SERV,'Physical service')]],133,459,2,8,1.3)
    ax_d=box(fig,327,228,171,193)
    orders = [
        ("grassland", "Grassland (10 of 22 with P < 1)", ["IND-H-011", "IND-H-009", "IND-H-035", "IND-H-015", "IND-S-009", "IND-H-037", "IND-H-017", "IND-H-033", "IND-S-010", "IND-H-016"]),
        ("cropland", "Cropland (7 of 22 with P < 1)", ["IND-H-011", "IND-H-033", "IND-H-035", "IND-H-009", "IND-S-009", "IND-S-003", "IND-H-032"]),
        ("river", "River (4 of 22 with P < 1)", ["IND-S-013", "IND-H-011", "IND-H-042", "IND-H-009"]),
    ]
    kg_idx = kg_all.set_index(["ecosystem_code", "entity_id"])

    y_pos, y_lbls = [], []
    cur_y = 0.0
    for g_idx, (eco, ename, ids) in enumerate(orders):
        check(set(ids)==set(kg_all[(kg_all.ecosystem_code==eco)&(kg_all.top_k<1)].entity_id),"P < 1")
        ax_d.axhspan(cur_y - 0.44, cur_y + 0.44, facecolor="#EEF2F7", edgecolor="none", zorder=2.5)
        ax_d.text(0.01, cur_y, ename, fontsize=7.55, fontweight="bold", color="#0F172A", va="center", ha="left", zorder=4)
        cur_y += 1.05
        for eid in ids:
            row = kg_idx.loc[eco, eid]
            p = float(row.top_k)
            is_spec = row.selection_class == "type_specific"
            dcol = C_HEALTH if row.indicator_domain == "health" else C_SERV
            if p > 0:
                ax_d.hlines(cur_y, 0.0, p, color="#94A3B8", lw=0.8, zorder=1)
            ax_d.scatter(
                [p], [cur_y], marker="D" if is_spec else "o",
                s=22 if is_spec else 20, facecolor=dcol,
                edgecolor="#0F172A" if is_spec else "white",
                linewidth=0.65 if is_spec else 0.4, zorder=3,
            )
            lbl_p = "0" if p == 0 else ("<0.01" if p < 0.01 else (">0.99" if p >= 0.995 else f"{p:.2f}"))
            ax_d.text(p + 0.037, cur_y, lbl_p, fontsize=7.1, bbox=dict(boxstyle="square,pad=.03",fc="white",ec="none"), va="center", ha="left", color="#1E293B")
            y_pos.append(cur_y)
            y_lbls.append(LABELS[eid])
            cur_y += 1.0
        if g_idx < 2:
            cur_y += 0.35

    ax_d.set_ylim(cur_y-.20,-.75)
    ax_d.axvline(0.5, color="#94A3B8", linestyle="--", lw=0.65,zorder=0)
    ax_d.axvline(0.8, color="#94A3B8", linestyle="--", lw=0.65,zorder=0)
    ax_d.set_yticks(y_pos)
    ax_d.set_yticklabels(y_lbls, fontsize=7.45)
    ax_d.tick_params(axis="y", length=0, pad=2)
    ax_d.set_xlim(-0.04, 1.205)
    ax_d.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax_d.tick_params(axis="x", labelsize=7.3)
    ax_d.set_xlabel("Top $k$ frequency ($P$)", fontsize=FS_AXIS, fontweight="bold")
    ax_d.spines["top"].set_visible(False)
    legend(fig,[Line2D([],[],marker=mk,ls='none',markeredgecolor=INK,markerfacecolor='#748499',markersize=4.8,
                       markeredgewidth=.5,label=lab) for mk,lab in [('o','Shared core'),('D','Addition')]],408,459,2,8,1.2)
    save_final(fig,'Figure_06')


def build_fig07(stats):
    fig=canvas(407)
    tag(fig,5,10,'a')
    tag(fig,5,206,'b')
    tag(fig,256,206,'c')
    legend(fig,[
      Line2D([],[],marker='o',ls='none',mfc='white',mec=C_FREQ,mew=1.1,ms=6,label='Frequency baseline'),
      Line2D([],[],marker='o',ls='none',mfc=C_HEALTH,mec=INK,mew=.5,ms=6,label='TEIKG'),
      mpatches.Patch(fc='#EFF4F9',ec='#BCCBDD',label='Domain quota'),
      Line2D([],[],marker='o',ls='none',mfc=C_GAP,mec=INK,mew=.5,ms=5.5,label='Decrease under TEIKG')
    ],265,11,4,8.0,1.45,1.45)
    dom_rows=[('Health\n(14)',0,C_HEALTH),('Physical\nservice (6)',1,C_SERV),('Monetary\n(2)',2,C_MON)]
    for i,(eco,ename) in enumerate(zip(ECOS,ECO_NAMES)):
        ax=box(fig,48+155*i,56,140,108)
        f_m=stats[eco]['frequency']['measurable']
        k_m=stats[eco]['graph']['measurable']
        tot_f,tot_k=sum(f_m),sum(k_m)
        pf,pk=tot_f/22*100,tot_k/22*100
        ft(fig,118+155*i,37,f'{ename}\n{tot_f}/22 ({pf:.1f}%)  →  {tot_k}/22 ({pk:.1f}%)',8.1,bold=True,
           linespacing=1.15,bbox=dict(boxstyle='round,pad=.36',fc='#EFF6FF',ec='#BED8FC',lw=.65))
        for r_i,(_,k,col) in enumerate(dom_rows):
            vf,vk=f_m[k],k_m[k]
            diff=vk-vf
            ax.barh(r_i,QUOTA[k],height=.34,color='#ECF1F7',edgecolor='none',zorder=0)
            if diff:
                ac=col if diff>0 else C_GAP
                if abs(diff)>1:
                    ax.annotate('',xy=(vk,r_i),xytext=(vf,r_i),
                                arrowprops=dict(arrowstyle='-|>',color=ac,lw=1.65,shrinkA=3.5,shrinkB=4.35,mutation_scale=9.0))
                else:
                    ax.plot([vf,vk],[r_i,r_i],color=ac,lw=1.3)
                ax.scatter(vf,r_i,s=31 if abs(diff)>1 else 23,fc='white',ec=C_FREQ,lw=1.1,zorder=4)
                ax.scatter(vk,r_i,s=36 if abs(diff)>1 else 25,fc=ac,ec=INK,lw=.55,zorder=4)
                tagdiff=f'{diff:+d}'.replace('-','−')
                ax.text(max(vf,vk)+.76,r_i,f'{vk} ({tagdiff})',ha='left',va='center',color='#006DAA' if diff>0 else '#C1153C',
                        fontweight='bold',fontsize=8.0)
            else:
                ax.scatter(vf,r_i,s=48,fc='white',ec=C_FREQ,lw=1.05,zorder=4)
                ax.scatter(vk,r_i,s=17,fc=col,ec=INK,lw=.42,zorder=5)
                ax.text(vk+.78,r_i,f'{vk} (0)',ha='left',va='center',fontsize=8.0,color='#475569')
        ax.set_xlim(0,17.55)
        ax.set_ylim(2.55,-.55)
        ax.set_xticks([0,5,10,14])
        ax.set_yticks([0,1,2],[item[0] for item in dom_rows] if i==0 else ['']*3,fontsize=8.3,fontweight='bold')
        ax.tick_params(axis='y',length=0,pad=4)
        ax.spines['bottom'].set_bounds(0,14)
    ft(fig,265,189,'Measurable indicators by domain (change from frequency baseline in parentheses)',8.65,bold=True)
    def diverge(ax_i,key,avail_cols,labels_leg,xlab,x0):
        y_rows, y_names = [], []
        pos_y = 0.0
        for eco, ename in zip(ECOS, ECO_NAMES):
            for m_key, m_lbl in [("frequency", "Freq."), ("graph", "TEIKG")]:
                vals = stats[eco][m_key][key]
                avail_vals, gap_val = vals[:3], vals[3]
                if gap_val > 0:
                    ax_i.barh(pos_y, -gap_val, left=0, height=0.62, color="#E2E8F0", edgecolor="#94A3B8", lw=0.6, hatch="//")
                    ax_i.text(-gap_val / 2.0, pos_y, str(gap_val), fontsize=7.75, fontweight="bold", color="#334155", ha="center", va="center")
                cur_left = 0.0
                for v_seg, c_seg in zip(avail_vals, avail_cols):
                    if v_seg == 0:
                        continue
                    ax_i.barh(pos_y, v_seg, left=cur_left, height=0.62, color=c_seg, edgecolor="white", lw=0.55)
                    if v_seg >= 2:
                        ax_i.text(cur_left + v_seg / 2.0, pos_y, str(v_seg), fontsize=7.75, fontweight="bold", color="white", ha="center", va="center")
                    elif v_seg == 1:
                        ax_i.text(cur_left + v_seg + 0.35, pos_y, "1", fontsize=7.65, fontweight="bold", color="#1E293B", ha="left", va="center")
                    cur_left += v_seg
                y_rows.append(pos_y)
                y_names.append(f"{ename}  {m_lbl}")
                pos_y += 0.85
            pos_y += 0.45

        ax_i.invert_yaxis()
        ax_i.axvline(0, color="#0F172A", lw=1.0, zorder=4)
        ax_i.set_yticks(y_rows)
        ax_i.set_yticklabels(y_names, fontsize=7.55, fontweight="bold")
        ax_i.tick_params(axis='y',length=0,pad=3)
        ax_i.set_xlim(-13.3,22.35)
        ax_i.set_ylim(y_rows[-1]+.6,-.6)
        ax_i.set_xticks([-10,-5,0,5,10,15,20],[10,5,0,5,10,15,20],fontsize=7.8)
        ax_i.set_xlabel(xlab,fontsize=8.45,fontweight='bold')
        patches=[mpatches.Patch(facecolor=c,label=l)for c,l in zip(avail_cols,labels_leg[:3])]
        patches.append(mpatches.Patch(facecolor='#E2E8F0',edgecolor='#94A3B8',hatch='//',label=labels_leg[3]))
        legend(fig,patches,x0,387,2,7.75,1.1,1.2)
    diverge(box(fig,71,220,174,125),'measurement',[TEAL,'#027AB8','#C56D07'],
            ['Existing grid or local calculation','Proxy estimate','Monetary scenario','Unavailable'],
            '← Unavailable    |    Measurable →',131)
    diverge(box(fig,323,220,175,125),'temporal',['#1E3A8A','#3477DC','#C56D07'],
            ['Values for four dates','Documented update route','Statistical update route','No documented route'],
            '← No route    |    Record or update route →',381)
    save_final(fig,'Figure_07')


def _bezier_ribbon(ax, x0: float, y0_bot: float, y0_top: float, x1: float, y1_bot: float, y1_top: float, color: str, alpha: float = 0.36) -> None:
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0_bot),
        (xm, y0_bot), (xm, y1_bot), (x1, y1_bot),
        (x1, y1_top),
        (xm, y1_top), (xm, y0_top), (x0, y0_top),
        (x0, y0_bot),
    ]
    codes = [
        MplPath.MOVETO,
        MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4,
        MplPath.CLOSEPOLY,
    ]
    patch = mpatches.PathPatch(MplPath(verts, codes), facecolor=color, edgecolor=color, lw=0.4, alpha=alpha, zorder=2)
    ax.add_patch(patch)

def build_fig08(fig8_obs,fig8_ranks,retention):
    fig=canvas(434)
    for x,y,l in [(5,10,'a'),(254,10,'b'),(5,219,'c'),(254,219,'d')]:
        tag(fig,x,y,l)
    a=box(fig,35,23,198,137)
    sub=fig8_obs[fig8_obs.panel=='a']
    xx=np.arange(len(sub))
    mc,rc=sub.n1.to_numpy(),sub.n2.to_numpy()
    ym,yr=mc/66*100,rc/34*100
    # Categorical comparisons: M4 is the no-bonus counterpart to M5.
    a.axvspan(2.51,3.49,fc='#EFF6FF',ec='none')
    a.axvspan(3.50,5.52,fc='#EFFBF2',ec='none')
    a.set_xlim(-.54,5.52)
    a.set_ylim(0,117)
    a.text(3,108,'Score',color=C_TEIKG,ha='center',va='center',fontsize=7.55,fontweight='bold')
    a.text(4.5,108,'Core + additions',color='#166534',ha='center',va='center',fontsize=7.55,fontweight='bold')
    a.plot(xx,ym,'-o',color=C_TEIKG,lw=1.9,ms=6.4,mec='white',mew=.7,label='Measurable selections ($n$ = 66)',zorder=4)
    a.plot(xx,yr,'--D',color=TEAL,lw=1.6,ms=5.3,mec='white',mew=.65,label='Direct matches ($n$ = 34)',zorder=4)
    a.set_yticks(np.arange(0,101,20))
    a.set_ylabel('Percentage (%)',fontsize=8.5,fontweight='bold')
    a.set_xticks(xx,['M0\nFreq.','M1\nGates','M2\nPool','M3\nScore','M4\nNo bonus','M5\nTEIKG'],fontsize=7.45,fontweight='bold')
    a.grid(axis='y',ls=':',lw=.45,color='#B4C0CD')
    a.set_axisbelow(True)
    for i in range(6):
        for is_meas,rate,clr,offset in [(True,ym[i],C_TEIKG,[11,-11,12,13,-13,11][i]),
                                        (False,yr[i],TEAL,[10,-12,10,-11,11,-10][i])]:
            num=(mc if is_meas else rc)[i]
            xoffset = ([4,0,-6,-5,6,-4] if is_meas else [3,0,0,0,2,-3])[i]
            a.annotate(f'{rate:.1f}% ({num})',(i,rate),xytext=(xoffset,offset),textcoords='offset points',
                       ha='center',va='center',fontsize=7.25,fontweight='bold',color=clr,zorder=5)
    legend(fig,a.get_legend_handles_labels()[0],126,197,1,7.85,1.,2.2)
    ax_b=box(fig,311,23,147,137)
    sub_b = fig8_obs[fig8_obs.panel == "b"].reset_index(drop=True)
    b_rows = [r.replace("Validation feasibility", "Validation\nfeasibility") for r in sub_b["item"]]
    bb = sub_b[["n1", "n2"]].to_numpy(dtype=int)
    nb = sub_b["denominator"].to_numpy(dtype=int)
    pct_b = 100.0 * bb / nb[:, None]

    im_b = squares(ax_b,pct_b,'Blues',0,100)
    for r_i in range(len(b_rows)):
        for c_i in range(2):
            val_p = pct_b[r_i, c_i]
            fg = "white" if val_p > 55.0 else "#0F172A"
            ax_b.text(c_i, r_i, f"{bb[r_i, c_i]}/{nb[r_i]}  ({val_p:.0f}%)",
                      ha="center", va="center", fontsize=7.8, fontweight="bold", color=fg)
    ax_b.set_xticks([0, 1])
    nfp, nrec = fig8_obs.attrs["focal"]
    ax_b.set_xticklabels([f"FP removal\n{nfp} focal claims", f"Recoding\n{nrec:,} focal claims"], fontsize=7.65, fontweight="bold")
    ax_b.set_yticks(range(len(b_rows)))
    ax_b.set_yticklabels(b_rows, fontsize=7.8)
    ax_b.tick_params(length=0, pad=4)
    for sp in ("top", "right", "bottom", "left"):
        ax_b.spines[sp].set_visible(True)
        ax_b.spines[sp].set_linewidth(0.7)
    cb_b=fig.colorbar(im_b,cax=box(fig,464,23,6.5,137),ticks=np.arange(0,101,20))
    cb_b.ax.tick_params(labelsize=7.4,pad=2)
    cb_b.set_label("Changed (%)",fontsize=8.0,labelpad=3)
    cb_b.solids.set_rasterized(False)
    cb_b.solids.set_edgecolor("face")
    cb_b.solids.set_linewidth(0.42)

    # Trace each original addition to retention or replacement. Ribbon height is count.
    a=box(fig,5,231,236,184)
    a.set(xlim=(0,236),ylim=(0,184))
    a.axis('off')
    ret=retention.set_index(['tier','ecosystem','domain'])
    def tall(tier):
        r=ret.loc[tier]
        return f'{r.retained.sum()}/{r.original.sum()}'
    total=f'{ret.retained.sum()}/{ret.original.sum()}'
    a.text(118,174,'Retained '+total+' overall     Core '+tall('shared_core')+'     Monetary '+tall('monetary'),
        color=C_TEIKG,ha='center',va='center',fontsize=7.8,fontweight='bold',
        bbox=dict(boxstyle='round,pad=.48',fc='#EFF6FF',ec='#ABCAF8',lw=.7))
    count=ret.loc['addition']
    s,h='service_physical','health'
    xL,xM,xR=46,112,177
    width=8.6
    scale=9.5
    origins=[105,58,11]
    centers={s:86,h:11}
    end={True:48,False:11}
    def node(x,y,n,color):
        a.add_patch(mpatches.Rectangle((x,y),width,n*scale,facecolor=color,edgecolor=INK,lw=.7,zorder=3))
    for i,eco in enumerate(ECO_NAMES):
        size0=count.loc[eco].original.sum()
        node(xL,origins[i],size0,'#334155')
        a.text(xL-3,origins[i]+size0*scale/2,f'{eco}\n({size0})',ha='right',va='center',fontweight='bold',fontsize=8.1)
    for domain,nm,c in [(s,'Physical service',C_SERV),(h,'Health',C_HEALTH)]:
        b=count.xs(domain,level='domain')
        n=b.original.sum()
        node(xM,centers[domain],n,c)
        a.text(xM+.5*width,centers[domain]+n*scale+6.5,f'{nm} ({b.retained.sum()}/{n})',
               color='#B65F00' if domain==s else '#036A9C',ha='center',va='center',fontweight='bold',fontsize=8.25,
               zorder=5,bbox=dict(boxstyle='round,pad=.11',fc='white',ec='none',alpha=.96))
    nr=count.retained.sum()
    for y,n,lab,c in [(end[True],nr,'Retained',C_SHARED),(end[False],count.original.sum()-nr,'Replaced',C_GAP)]:
        node(xR,y,n,c)
        a.text(xR+width+3,y+n*scale/2,f'{lab}\n{n} / {count.original.sum()}',color=INK if c==C_SHARED else '#CB143D',
               ha='left',va='center',fontsize=8.2,fontweight='bold')
    cursor=centers.copy()
    for i in [2,1,0]:
        low=origins[i]
        for domain,c in [(h,C_HEALTH),(s,C_SERV)]:
            rec=count.loc[(ECO_NAMES[i],domain)]
            delta=scale*rec.original
            _bezier_ribbon(a,xL+width,low,low+delta,xM,cursor[domain],cursor[domain]+delta,c,.36)
            cursor[domain]+=delta
            low+=delta
    for domain,c in [(h,C_HEALTH),(s,C_SERV)]:
        low=centers[domain]
        for eco in ECO_NAMES[::-1]:
            rec=count.loc[(eco,domain)]
            for kept,n in [(False,rec.original-rec.retained),(True,rec.retained)]:
                if not n: continue
                delta=scale*n
                _bezier_ribbon(a,xM+width,low,low+delta,xR,end[kept],end[kept]+delta,c if kept else C_GAP,.36 if kept else .52)
                end[kept]+=delta
                low+=delta
    ft(fig,123,417,'Retention of additions after recoding validation as use',8.2,bold=True)
    ax_d=box(fig,323,231,174,154)
    m5_h = fig8_ranks[(fig8_ranks.scenario == "M5") & (fig8_ranks.domain == "health")].set_index(["ecosystem", "indicator_id"])["rank"]
    s2_h = fig8_ranks[(fig8_ranks.scenario == "S2") & (fig8_ranks.domain == "health")].set_index(["ecosystem", "indicator_id"])["rank"]

    groups_d = [
        ("Grassland", [("IND-H-006", "NPP"), ("IND-H-003", "NDVI"), ("IND-H-002", "FVC")]),
        ("Cropland", [("IND-H-003", "NDVI"), ("IND-H-006", "NPP"), ("IND-H-002", "FVC")]),
        ("River", [("IND-H-041", "Soil and water salinity"), ("IND-H-042", "Ecological flow\ncompliance"), ("IND-H-034", "Impervious surface\nproportion")]),
    ]

    y_ticks_d, y_lbls_d = [], []
    cy = 0.0
    for g_i, (eco_title, items_d) in enumerate(groups_d):
        ax_d.axhspan(cy - 0.38, cy + 0.38, facecolor="#EEF2F7", zorder=0)
        ax_d.text(0.75, cy, eco_title, fontsize=8.05, fontweight="bold", color="#0F172A", va="center", ha="left")
        y_start_band = cy + 0.55
        cy += 0.92
        for eid, short_lbl in items_d:
            r0 = int(m5_h.loc[eco_title, eid])
            r1 = int(s2_h.loc[eco_title, eid])
            crossed = (r0 <= 2) ^ (r1 <= 2)
            lcol = C_GAP if crossed else "#94A3B8"
            if r0 != r1:
                ax_d.annotate(
                    "", xy=(r1, cy), xytext=(r0, cy),
                    arrowprops=dict(arrowstyle="-|>", color=lcol, lw=1.35 if crossed else 0.95, shrinkA=3.5, shrinkB=4.0, mutation_scale=8.5),
                    zorder=3,
                )
                ax_d.scatter([r0], [cy], marker="o", s=28, facecolor=C_TEIKG, edgecolor="white", lw=0.45, zorder=4)
                ax_d.scatter([r1], [cy], marker="D", s=25, facecolor="#FB923C", edgecolor="#0F172A", lw=0.55, zorder=5)
            else:
                ax_d.scatter([r0], [cy], marker="o", s=54, facecolor=C_TEIKG, edgecolor="white", lw=0.45, zorder=4)
                ax_d.scatter([r1], [cy], marker="D", s=12, facecolor="#FB923C", edgecolor="white", lw=0.45, zorder=5)
            y_ticks_d.append(cy)
            y_lbls_d.append(short_lbl)
            cy += 1.64 if "\n" in short_lbl else (1.30 if eid=="IND-H-041" else .90)
        y_end_band = cy - 0.42
        ax_d.fill_betweenx([y_start_band, y_end_band], 0.6, 2.5, facecolor="#EFF6FF", zorder=0)
        ax_d.vlines(2.5, y_start_band, y_end_band, colors="#475569", linestyles="--", lw=0.9, zorder=2)
        if g_i < 2:
            cy += 0.25

    ax_d.set_ylim(cy-.25,-.63)
    ax_d.set_xlim(0.6, 6.45)
    ax_d.set_xticks(range(1, 7))
    ax_d.tick_params(axis="x", labelsize=7.4)
    ax_d.set_yticks(y_ticks_d)
    ax_d.set_yticklabels(y_lbls_d, fontsize=7.55)
    ax_d.tick_params(axis="y", length=0, pad=3)
    ax_d.set_xlabel("Rank among eligible health additions", fontsize=8.55, fontweight="bold")
    ax_d.spines["top"].set_visible(False)
    ax_d.spines["right"].set_visible(False)

    leg_d = [
        Line2D([], [], marker="o", linestyle="None", color=C_TEIKG, markersize=5.0, label="Original"),
        Line2D([], [], marker="D", linestyle="None", markerfacecolor="#FB923C", markeredgecolor="#0F172A", markeredgewidth=0.55, markersize=4.8, label="Recoded"),
        Line2D([], [], color="#475569", linestyle="--", lw=0.9, label="Cutoff"),
    ]
    legend(fig,leg_d,401,422,3,7.8,1.35,1.35)
    save_final(fig,'Figure_08',detail=(249,0,504,225))


def main():
    global OUT,args
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--input',type=Path,default=FALLBACK if FALLBACK.exists() else HERE.parent)
    cli.add_argument('--tables',type=Path,help='Read the analysis CSVs from a separate checked outputs directory.')
    cli.add_argument('--out',type=Path,default=HERE/'figures')
    cli.add_argument('--preview',action='store_true',help='Only make layout PNG files.')
    cli.add_argument('--only',type=int,choices=range(4,9),nargs='+',default=[4,5,6,7,8])
    args=cli.parse_args()
    OUT=args.out
    OUT.mkdir(exist_ok=True,parents=True)
    s,m,stats,weights,obs,ranks,retention=load_inputs(args.input,args.tables)
    if 4 in args.only: build_fig04(s)
    if 5 in args.only: build_fig05(s,m,stats)
    if 6 in args.only: build_fig06(s,weights,stats)
    if 7 in args.only: build_fig07(stats)
    if 8 in args.only: build_fig08(obs,ranks,retention)
if __name__=="__main__":
    main()
