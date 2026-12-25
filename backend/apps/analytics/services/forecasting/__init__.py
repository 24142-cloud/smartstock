"""Demand forecasting: weekly demand per product, candidate models, model selection by
rolling-origin backtest (``backend/CLAUDE.md`` « Demand forecasting »).

Pure NumPy / pandas / scikit-learn code: no ORM here (``apps.analytics.services.data``
reads the database, ``apps.analytics.services.forecasts`` stores the results).
"""
