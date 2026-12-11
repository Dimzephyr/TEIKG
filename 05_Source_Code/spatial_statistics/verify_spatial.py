"""Recalculate the eight-class diagnostics and 153 correlations on the fixed Ningxia grid."""
from pathlib import Path
import argparse,json
import numpy as np
import pandas as pd
from scipy.stats import kruskal
from sklearn.feature_selection import mutual_info_classif

def verify(base):
    read=lambda n:pd.read_csv(base/n,float_precision="round_trip")
    grid=read("ningxia_1km_grid.csv").sort_values("analysis_row").set_index("grid_id")
    cls=read("ningxia_ecosystem_classes.csv").set_index("grid_id").dominant_class_code.reindex(grid.index)
    values=read("indicator_values_2025.csv").set_index("grid_id").reindex(grid.index)
    ref=read("spatial_diagnostics.csv").set_index("indicator_id")
    pairs=read("indicator_correlations.csv")
    eligible=grid.eligible_25ha.eq(1)
    computed=[]
    for ind,expected in ref.iterrows():
        # Spatial discrimination uses all finite values across the eight classes. The scoped
        # finite-value denominator used by the separate measurability check is indicator-specific.
        mask=eligible&cls.isin(range(1,9))&np.isfinite(values[ind])
        frame=pd.DataFrame({"value":values.loc[mask,ind],"class_code":cls[mask]})
        grouped=frame.groupby("class_code")
        groups=[grp.value.to_numpy(float) for _,grp in grouped if len(grp)>=10]
        h,p=kruskal(*groups)
        x=frame.value
        total=((x-x.mean())**2).sum()
        between=sum(len(grp)*(grp.value.mean()-x.mean())**2 for _,grp in grouped)
        eta=between/total if total>0 else 0.
        mi=mutual_info_classif(frame[["value"]].to_numpy(dtype=float),frame.class_code.to_numpy(int),
                               discrete_features=False,random_state=20260801)[0]
        assert len(frame)==expected.analysis_grid_count and frame.class_code.nunique()==expected.ecosystem_group_count
        # The reference records H, eta squared, and MI to eight decimal places.
        np.testing.assert_allclose([eta,h,mi],[expected.eta_squared,expected.kruskal_h,expected.mutual_information],
                                   atol=5.1e-9,rtol=1e-12,err_msg=ind)
        np.testing.assert_allclose(p,expected.kruskal_p,rtol=1e-9,atol=np.finfo(float).tiny,err_msg=ind)
        computed.append((eta,mi,p))
    ids=sorted(set(pairs.indicator_id_a)|set(pairs.indicator_id_b))
    corr=values.loc[eligible,ids].corr(method="spearman",min_periods=100)
    for q in pairs.itertuples(index=False):
        np.testing.assert_allclose(corr.loc[q.indicator_id_a,q.indicator_id_b],q.spearman_rho,atol=1e-12,rtol=1e-12)
    ds=np.asarray(computed)
    return {"indicators_recomputed":len(computed),"all_kruskal_p_below_0_001":bool((ds[:,2]<.001).all()),
            "median_eta_squared":float(np.median(ds[:,0])),"median_mutual_information":float(np.median(ds[:,1])),
            "all_scope_health_indicators":len(ids),"pair_count":len(pairs),
            "abs_spearman_ge_0_80":int(pairs.absolute_rho.ge(.80).sum()),
            "abs_spearman_ge_0_95":int(pairs.absolute_rho.ge(.95).sum())}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=Path(__file__).resolve().parents[2]/"04_Ningxia_Regional_Data")
    print(json.dumps(verify(parser.parse_args().data),indent=2))

