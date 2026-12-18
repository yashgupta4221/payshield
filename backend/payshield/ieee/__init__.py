"""Real-data track: the IEEE-CIS fraud dataset (Vesta, ~590k anonymised e-commerce transactions).

Pipeline (each step writes files the next step reads):
    prepare     raw CSVs -> one sorted parquet + train/validation/test parquet (70/15/15 by time)
    check       sanity checks on the raw data                       -> reports/ieee/data_check.json
    eda         what the data looks like                            -> reports/ieee/eda.json
    split       how the time split looks                            -> reports/ieee/temporal_split.json
    experiments several LR / CatBoost runs, judged on VALIDATION   -> artifacts/ieee/experiments.csv
    thresholds  cheapest review/block thresholds on VALIDATION      -> artifacts/ieee/selected.json
    evaluate    the frozen model scored ONCE on the held-out TEST   -> reports/ieee/final_test_metrics.json
    analysis    what didn't work (validation vs test, weak segments) -> reports/ieee/failure_analysis.json
"""
