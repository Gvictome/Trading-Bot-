import numpy as np, pandas as pd
from typing import Dict, List
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from .feature_map import FeatureVectorizer

class MLPatternLearner:
    def __init__(self):
        self.vec = FeatureVectorizer()
        self.pipe_a = Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced"))])
        self.pipe_b = Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced"))])
        self.pipe_c = Pipeline([("scaler", StandardScaler()), ("rf", RandomForestClassifier(n_estimators=200, max_depth=12, class_weight="balanced"))])
        self.fitted = False

    def train_on_historical(self, df: pd.DataFrame):
        self.vec.fit(df.iloc[0]["indicators_at_entry"])
        X = []; yA=[]; yB=[]; yC=[]
        for _, r in df.iterrows():
            feats = self.vec.transform(r["indicators_at_entry"])[0]
            X.append(feats); p = r["pnl_percentage"]
            yA.append(1 if p>5 else 0); yB.append(1 if 2<=p<=5 else 0); yC.append(1 if 0<=p<2 else 0)
        X = np.array(X)
        self.pipe_a.fit(X,yA); self.pipe_b.fit(X,yB); self.pipe_c.fit(X,yC)
        self.fitted = True

    def predict_setup_grade(self, indicators: Dict[str, Dict[str, float]]):
        if not self.fitted: raise RuntimeError("Model not trained")
        X = self.vec.transform(indicators)
        pa = float(self.pipe_a.predict_proba(X)[0,1])
        pb = float(self.pipe_b.predict_proba(X)[0,1])
        pc = float(self.pipe_c.predict_proba(X)[0,1])
        probs = {"A":pa, "B":pb, "C":pc}
        grade = max(probs, key=probs.get); conf = probs[grade]
        return grade, conf, {"ml_probabilities": probs, "pattern_matches": [], "key_indicators": {}}
