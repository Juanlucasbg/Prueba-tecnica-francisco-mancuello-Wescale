import pytest

import forge.config as cfg


def test_rejects_identical_models(monkeypatch):
    # If both models are the same, priors can never change the model choice —
    # the learning loop would silently do nothing. Catch it at startup.
    monkeypatch.setattr(cfg, "MODEL_CHEAP", cfg.MODEL_DEFAULT)
    with pytest.raises(ValueError):
        cfg._validate()


def test_rejects_alpha_out_of_range(monkeypatch):
    monkeypatch.setattr(cfg, "EWMA_ALPHA", 1.5)
    with pytest.raises(ValueError):
        cfg._validate()


def test_rejects_zero_max_attempts(monkeypatch):
    monkeypatch.setattr(cfg, "MAX_ATTEMPTS", 0)
    with pytest.raises(ValueError):
        cfg._validate()


def test_default_config_is_valid():
    cfg._validate()  # must not raise with the shipped defaults
