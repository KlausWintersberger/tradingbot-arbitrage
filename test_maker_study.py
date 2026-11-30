"""Synthetic cash-flow and observation-timing checks for the passive quote diagnostic."""
from decimal import Decimal as D
import unittest

from maker_study import assess, bid_offer, buy, cash_size, coefficient_limit, fees_for, next_markout


class MakerStudyTests(unittest.TestCase):
    def setUp(self):
        self.legs=(("lower","yes"),("upper","no"),("range","no"))
        self.rates={t:(D(".07"),D(0)) for t,s in self.legs}
        self.frame={t:dict(yes=[(".31","30")],no=[(".71","20")],
                           cycle=1,sent=10,received=12,status="active") for t,s in self.legs}

    def test_correct_bid_side_queue_and_spread(self):
        quote=bid_offer(self.frame["range"],"no")
        self.assertEqual(quote,(D(".69"),D(".71"),D(30)))
        self.frame["range"]["no"]=[(".68","20")]
        self.assertIsNone(bid_offer(self.frame["range"],"no"))

    def test_actual_fee_classes_and_unsupported(self):
        self.assertEqual(fees_for(dict(fee_type="quadratic",fee_multiplier=1),{}),(D(".07"),D(0)))
        self.assertEqual(fees_for(dict(fee_type="quadratic",fee_multiplier=1),
                                  dict(fee_type_override="quadratic_with_maker_fees",fee_multiplier_override=2)),
                         (D(".14"),D(".035")))
        with self.assertRaises(ValueError):
            fees_for(dict(fee_type="custom",fee_multiplier=1),{})

    def test_partial_depth_and_direct_fee_rounding(self):
        self.assertIsNone(buy(self.frame,self.legs[1],21,self.rates))
        self.assertEqual(buy(self.frame,self.legs[1],1,self.rates),(D(".71"),D(".0145")))
        self.assertEqual(buy(self.frame,self.legs[1],1,self.rates,True),(D(".69"),D("0")))
        obs=assess(self.frame,self.legs,1,self.rates,1000)
        self.assertEqual(obs["conditional_net"],2-D(".69")-D(".31")-D(".0150")-D(".71")-D(".0145"))
        self.assertEqual(obs["range_price_saving"],D(".02"))

    def test_no_markout_from_same_or_stale_book(self):
        obs=assess(self.frame,self.legs,1,self.rates,200000)
        result=next_markout(obs,self.frame,self.legs,self.rates,200000)
        self.assertEqual(result["next_state"],"missing_or_stale")
        later={t:dict(v,sent=10010,received=10013) for t,v in self.frame.items()}
        self.assertEqual(next_markout(obs,later,self.legs,self.rates,200000)["next_state"],"missing_or_stale")

    def test_later_touch_keeps_missing_hedge_unknown(self):
        obs=assess(self.frame,self.legs,1,self.rates,20000)
        later={t:dict(v,sent=400,received=420) for t,v in self.frame.items()}
        later["range"].update(no=[(".68","20")],yes=[(".35","10")])
        later["lower"]["yes"]=[]
        marked=next_markout(obs,later,self.legs,self.rates,20000)
        self.assertEqual(marked["next_range_ask_touch"],1)
        self.assertEqual(marked["next_state"],"missing_hedge")
        self.assertIsNone(marked["next_conditional_net"])

    def test_common_uniform_fee_limit_and_capital(self):
        self.assertIsNone(coefficient_limit([D(".80"),D(".80"),D(".80")]))
        prices=[D(".40"),D(".60"),D(".99")]
        maximum=coefficient_limit(prices)
        from decimal import ROUND_CEILING
        def payable(rate):
            return sum(p+(rate*p*(1-p)).quantize(D(".0001"),rounding=ROUND_CEILING) for p in prices)
        self.assertLessEqual(payable(maximum),2)
        self.assertGreater(payable(maximum+D(".0001")),2)
        self.assertEqual([cash_size(v) for v in (100,500,1000,5000,10000)],[3,10,10,10,10])
