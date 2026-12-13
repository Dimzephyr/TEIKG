"""Recalculate four-date completeness, source-change diagnostics and one worked grid example per indicator."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
def main(out):
    ref=pd.read_csv(ROOT/"regional"/"temporal.csv")
    data=pd.read_csv(ROOT/"regional"/"temporal_values.csv.gz",float_precision="round_trip")
    out.mkdir(exist_ok=True,parents=True)
    results=[];examples=[]
    for row in ref.itertuples():
        grid=data.pivot(index="grid_key",columns="year",values=row.panel_field)[[2000,2010,2020,2025]]
        values=grid.to_numpy(dtype=float);assert values.shape==(53140,4)
        prior=np.abs(np.diff(values[:,:3],axis=1))/10
        prior_max=np.max(np.where(np.isfinite(prior),prior,-np.inf),axis=1)
        prior_max[(~np.isfinite(prior_max))|(prior_max<=1e-12)]=np.nan
        recent=np.abs(values[:,3]-values[:,2])/5
        ratio=recent/prior_max
        paired=grid[[2020,2025]].dropna()
        sd=np.sqrt(paired.var().mean())
        smd=(paired[2025].mean()-paired[2020].mean())/sd
        median_ratio=float(np.nanmedian(ratio))
        risk="high" if abs(smd)>=0.5 or median_ratio>=2 else ("medium" if abs(smd)>=0.2 or median_ratio>=1 else "low")
        complete=np.isfinite(values).all(axis=1);rate=complete.mean()
        np.testing.assert_allclose([rate,smd,median_ratio],[row.complete_four_period_rate,row.standardized_mean_difference_2020_2025,row.median_2020_2025_to_prior_rate_ratio],atol=6e-8)
        assert row.temporal_comparability_status==risk+"_source_break_risk"
        j=np.flatnonzero(complete & np.isfinite(ratio))[0]
        results.append([row.indicator_id,len(grid),int(complete.sum()),rate,len(paired),paired[2020].mean(),paired[2025].mean(),sd,smd,int(np.isfinite(ratio).sum()),median_ratio,risk])
        examples.append([row.indicator_id,grid.index[j],*values[j],*prior[j],recent[j],prior_max[j],ratio[j]])
    res_cols=["indicator_id","grid_count","complete_grid_count","complete_rate","paired_n_2020_25","mean_2020","mean_2025","pooled_sd","standardized_mean_difference","valid_rate_ratios","median_rate_ratio","source_change_risk"]
    ex_cols=["indicator_id","grid_key","value_2000","value_2010","value_2020","value_2025","annual_change_00_10","annual_change_10_20","annual_change_20_25","largest_prior_annual_change","rate_ratio"]
    pd.DataFrame(results,columns=res_cols).to_csv(out/"temporal_calculations.csv",index=False)
    pd.DataFrame(examples,columns=ex_cols).to_csv(out/"temporal_examples.csv",index=False)
    print("All nine four-date measures agree with the frozen indicator-level records.")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--output",type=Path,default=ROOT/"replayed");main(p.parse_args().output)

