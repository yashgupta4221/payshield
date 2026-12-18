from payshield.risk.synthetic import FEATURES, generate_payments, split_by_time


def test_fraud_rate_is_realistic():
    df = generate_payments(n=20_000, seed=1)
    assert 0.025 < df.is_fraud.mean() < 0.05


def test_all_features_present_and_no_missing_values():
    df = generate_payments(n=1_000, seed=2)
    assert set(FEATURES) <= set(df.columns)
    assert not df[FEATURES].isna().any().any()


def test_same_seed_gives_same_data():
    assert generate_payments(n=500, seed=3).equals(generate_payments(n=500, seed=3))


def test_split_is_chronological_with_no_overlap():
    train, val, test = split_by_time(generate_payments(n=2_000, seed=4))
    assert train.created_at.max() <= val.created_at.min()
    assert val.created_at.max() <= test.created_at.min()
    assert len(train) + len(val) + len(test) == 2_000
