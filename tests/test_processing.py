import numpy as np
import pytest
import unittest
from unittest.mock import patch
from nist_ir.processing import preprocess_spectrum, unit_conversion, MissingSpectrumError


class TestPreprocessSpectrum(unittest.TestCase):

    def test_output_shape(self):
        x = np.linspace(500, 3500, 100)
        y = np.random.rand(100)
        result, mask = preprocess_spectrum(x, y, n_bins=1800)
        assert result.shape == (1800,)
        assert mask.shape == (1800,)

    def test_output_dtype(self):
        x = np.linspace(500, 3500, 100)
        y = np.random.rand(100)
        result, mask = preprocess_spectrum(x, y)
        assert result.dtype == np.float32

    def test_mask_is_bool(self):
        x = np.linspace(500, 3500, 100)
        y = np.random.rand(100)
        _, mask = preprocess_spectrum(x, y)
        assert mask.dtype == bool

    def test_outside_range_is_zero(self):
        # Data only covers 500-3500, so grid points outside that range should be 0
        x = np.linspace(500, 3500, 100)
        y = np.ones(100)
        result, mask = preprocess_spectrum(x, y, wavenumber_min=400, wavenumber_max=4000)
        assert result[~mask].sum() == 0.0

    def test_unsorted_input(self):
        # jdx files are not guaranteed to be sorted, should handle this
        x = np.array([600.0, 400.0, 500.0, 700.0])
        y = np.array([0.5, 0.1, 0.3, 0.8])
        result, mask = preprocess_spectrum(x, y)
        assert result is not None
        assert not np.any(np.isnan(result))

    def test_flat_spectrum_no_crash(self):
        # Flat spectrum has std=0, should not divide by zero
        x = np.linspace(500, 3500, 100)
        y = np.ones(100)
        result, mask = preprocess_spectrum(x, y)
        assert not np.any(np.isnan(result))

    def test_no_negative_values_in_mask(self):
        x = np.linspace(500, 3500, 100)
        y = np.random.rand(100)
        result, mask = preprocess_spectrum(x, y)
        assert np.all(result[mask] >= 0.0)

    def test_custom_grid(self):
        x = np.linspace(500, 3500, 100)
        y = np.random.rand(100)
        result, mask = preprocess_spectrum(x, y, n_bins=900, wavenumber_min=400, wavenumber_max=4000)
        assert result.shape == (900,)


def _make_jcamp_data(xunits="1/CM", yunits="ABSORBANCE"):
    return {
        "x": np.linspace(500, 3500, 100),
        "y": np.random.rand(100),
        "xunits": xunits,
        "yunits": yunits,
    }


class TestUnitConversion(unittest.TestCase):

    @patch("nist_ir.processing.jcamp.jcamp_readfile")
    def test_absorbance_wavenumbers(self, mock_read):
        mock_read.return_value = _make_jcamp_data()
        result, mask = unit_conversion("fake.jdx")
        assert result.shape == (1800,)

    @patch("nist_ir.processing.jcamp.jcamp_readfile")
    def test_transmittance_converted(self, mock_read):
        # Transmittance input should be converted to absorbance without crashing
        mock_read.return_value = _make_jcamp_data(yunits="TRANSMITTANCE")
        result, mask = unit_conversion("fake.jdx")
        assert not np.any(np.isnan(result))

    @patch("nist_ir.processing.jcamp.jcamp_readfile")
    def test_micrometers_converted(self, mock_read):
        data = _make_jcamp_data(xunits="MICROMETERS")
        # Use micron values that convert to a reasonable wavenumber range
        data["x"] = np.linspace(2.5, 25.0, 100)
        mock_read.return_value = data
        result, mask = unit_conversion("fake.jdx")
        assert not np.any(np.isnan(result))

    @patch("nist_ir.processing.jcamp.jcamp_readfile")
    def test_missing_spectrum_raises(self, mock_read):
        mock_read.return_value = {
            "x": np.array([]),
            "y": np.array([]),
            "xunits": "1/CM",
            "yunits": "ABSORBANCE",
            "data processing": "NO SPECTRUM"
        }
        with pytest.raises(MissingSpectrumError):
            unit_conversion("fake.jdx")

    @patch("nist_ir.processing.jcamp.jcamp_readfile")
    def test_custom_grid_params(self, mock_read):
        mock_read.return_value = _make_jcamp_data()
        result, mask = unit_conversion("fake.jdx", n_bins=900, wavenumber_min=400, wavenumber_max=4000)
        assert result.shape == (900,)