import unittest
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from train_forecast import metrics
from inventory_planning import compute

class TestAnalytics(unittest.TestCase):
    def test_metrics(self):
        m=metrics([10,20],[12,17])
        self.assertAlmostEqual(m["WAPE"],5/30)
        self.assertAlmostEqual(m["MAE"],2.5)
    def test_inventory_risk(self):
        history=pd.DataFrame({"series_id":[1,1,1],"units":[10,10,10]})
        future=pd.DataFrame({"series_id":[1]*28,"day":range(1942,1970),"planned":[10]*28})
        p=compute(history,future,14)
        self.assertEqual(p.at[1,"assumed_on_hand"],70)
        self.assertEqual(p.at[1,"safety_stock"],0)
        self.assertEqual(p.at[1,"recommended_order"],70)
        self.assertEqual(p.at[1,"at_risk"],1)

if __name__=="__main__": unittest.main()

