from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from quality_research import evaluate, monthly_styles
from equity_research import metric, next_month


class QualityTests(unittest.TestCase):
    def test_entry_exit_and_annual_drag(self):
        observations=[(m,{"high":D(0),"bills":D(0)}) for m in range(1,13)]
        path=evaluate(observations,"high",50)
        expected=D(".9995")**2*D(".9975")*D(".995")
        self.assertAlmostEqual(metric(path)["multiple"],float(expected),places=12)

    def test_broad_benchmark_ignores_style_drag(self):
        row=[(200001,{"broad":D(".1"),"bills":D(0)})]
        self.assertEqual(evaluate(row,"broad",0),evaluate(row,"broad",150))

    def test_parse_named_bottom_and_top_in_value_weighted_monthly_table(self):
        text=["  Average Value Weight Returns -- Monthly",",Hi 10,Lo 10"]
        date=200001
        while date<=202512:
            text.append(f"{date},2,-3")
            date=next_month(date)
        with TemporaryDirectory() as folder:
            path=Path(folder)/"sample.zip"
            with ZipFile(path,"w") as z:
                z.writestr("portfolio.csv","\n".join(text+["","Average Equal Weighted Returns -- Monthly",",Lo 10,Hi 10"]))
            points=monthly_styles(path)
            self.assertEqual(len(points),312)
            self.assertEqual(points[201501],[D(".02"),D("-.03")])
            with ZipFile(path,"w") as z:
                z.writestr("portfolio.csv","\n".join(text[:5]+text[6:]))
            with self.assertRaisesRegex(ValueError,"missing month"):
                monthly_styles(path)
