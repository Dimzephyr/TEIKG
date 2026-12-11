"""Recalculate four-date completeness and source-change diagnostics of the nine landscape measures."""
import argparse,json,math
from pathlib import Path
import numpy as np
import pandas as pd

YEARS=[2000,2010,2020,2025]
RESTRICTED={"IND-H-001","IND-H-034"}

def category(smd,ratio):
    if abs(smd)>=0.5 or ratio>=2.0:return "high_source_break_risk"
    if abs(smd)>=0.2 or ratio>=1.0:return "medium_source_break_risk"
    return "low_source_break_risk"

def verify(base, full_panel=None):
    def read(n):return pd.read_csv(base/n,float_precision="round_trip")
    ref=read("temporal_source_risk.csv").set_index("indicator_id")
    counts=read("temporal_completeness.csv").set_index("indicator_id")
    summary=read("temporal_calculation_inputs.csv").set_index("indicator_id")
    flags=read("temporal_observation_flags.csv.gz").set_index(["grid_key","year"]).sort_index()
    values=read("temporal_landscape_statistics.csv.gz").set_index(["grid_key","year"]).sort_index()
    assert flags.index.is_unique and set(flags.index.get_level_values("year"))==set(YEARS)
    assert len(flags)==212560 and ((flags==0)|(flags==1)).all().all()
    assert values.index.equals(flags.index)
    if full_panel is not None:
        data=pd.read_parquet(full_panel,columns=["grid_id","year"]+ref.panel_field.tolist())
        data["grid_key"]=pd.factorize(data.grid_id,sort=True)[0]+1
        values=data.rename(columns={v:k for k,v in ref.panel_field.items()}).set_index(["grid_key","year"]).sort_index()
        assert values.index.equals(flags.index)
    replayed=[];summary_only=[];risk_totals={}
    for ind,item in ref.iterrows():
        matrix=values[ind].unstack("year").reindex(columns=YEARS)
        present=flags[ind].unstack("year").reindex(columns=YEARS).astype(bool)
        assert len(matrix)==53140 and int(present.all(axis=1).sum())==int(counts.loc[ind,"complete_grid_count"])
        for yr in YEARS:assert present[yr].sum()==counts.loc[ind,"finite_cells_"+str(yr)]
        np.testing.assert_allclose(present.all(axis=1).mean(),item.complete_four_period_rate,rtol=0,atol=5.1e-9)
        if full_panel is None and ind in RESTRICTED:
            assert matrix[[2000,2010,2020]].isna().all().all()
            assert np.array_equal(present[2025],np.isfinite(matrix[2025]))
            q=summary.loc[ind]
            smd=(q.mean_2025-q.mean_2020)/q.pooled_sd
            ratio=q.median_rate_ratio
            summary_only.append(ind)
        else:
            assert np.array_equal(np.isfinite(matrix.to_numpy()),present.to_numpy())
            arr=matrix.to_numpy()
            hist=np.abs(np.diff(arr[:,:3],axis=1))/10.
            previous=np.where(np.isfinite(hist),hist,-np.inf).max(axis=1)
            previous[~np.isfinite(previous)|(previous<=1e-12)]=np.nan
            rates=np.abs(arr[:,3]-arr[:,2])/5./previous
            ratio=float(np.nanmedian(rates))
            analysis=matrix[[2020,2025]].dropna()
            pooled=math.sqrt((analysis[2020].var()+analysis[2025].var())/2.)
            smd=(analysis[2025].mean()-analysis[2020].mean())/pooled
            np.testing.assert_allclose(np.mean(rates>2),item.rate_ratio_gt_2_grid_rate,atol=5.1e-9,rtol=0)
            for yr in YEARS:np.testing.assert_allclose(matrix[yr].median(),item["median_"+str(yr)],rtol=1e-12,atol=1e-12)
            replayed.append(ind)
        np.testing.assert_allclose([smd,ratio],[item.standardized_mean_difference_2020_2025,item.median_2020_2025_to_prior_rate_ratio],atol=5.1e-9,rtol=1e-12)
        risk=category(smd,ratio)
        assert risk==item.temporal_comparability_status
        risk_totals[risk]=risk_totals.get(risk,0)+1
    return {"panel_rows":len(flags),"indicators_with_cell_level_completeness":len(ref),
            "source_risk_from_cell_values":replayed,"source_risk_from_published_summary":summary_only,
            "min_complete_grid_count":int(counts.complete_grid_count.min()),
            "max_complete_grid_count":int(counts.complete_grid_count.max()),"risk_counts":risk_totals}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data",type=Path,default=Path(__file__).resolve().parents[2]/"04_Ningxia_Regional_Data")
    p.add_argument("--full-panel",type=Path,help="Optional original four-date project landscape parquet obtained with appropriate rights.")
    a=p.parse_args(); print(json.dumps(verify(a.data,a.full_panel),indent=2))

