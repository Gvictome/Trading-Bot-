from typing import Dict, List, Tuple, Optional
import json, numpy as np, os

class FeatureVectorizer:
    def __init__(self, path: str="data/feature_order.json"):
        self.path = path
        self.order: Optional[List[Tuple[str,str]]] = None

    def fit(self, indicators: Dict[str, Dict[str, float]]):
        order = []
        for cat in sorted(indicators.keys()):
            for key in sorted(indicators[cat].keys()):
                v = indicators[cat][key]
                try:
                    float(v); order.append((cat, key))
                except Exception:
                    pass
        self.order = order
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path,"w") as f: json.dump(self.order, f)
        return self

    def load(self):
        with open(self.path) as f:
            self.order = [tuple(x) for x in json.load(f)]
        return self

    def transform(self, indicators: Dict[str, Dict[str, float]]):
        if not self.order: raise RuntimeError("FeatureVectorizer not fitted")
        return np.array([float(indicators[c][k]) for (c,k) in self.order]).reshape(1,-1)
