"""Verify the approved estimators are usable in the project environment."""

import unittest

from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor


class EnvironmentTests(unittest.TestCase):
    def test_approved_estimators_load(self):
        for estimator in (
            LogisticRegression, DecisionTreeClassifier, RandomForestClassifier,
            LinearRegression, DecisionTreeRegressor, RandomForestRegressor, KMeans,
        ):
            with self.subTest(estimator=estimator.__name__):
                self.assertIsInstance(clone(estimator()), estimator)

    def test_category_vector_similarity(self):
        scores = cosine_similarity([[1, 0]], [[1, 0], [0, 1]])
        self.assertEqual(scores.tolist(), [[1.0, 0.0]])
