import os
import numpy as np
import h5py
import jcamp
from scipy.interpolate import CubicSpline

nonzero_shift = 1e-9


class MissingSpectrumError(Exception):
    """Raised when a JCAMP file contains no spectral data."""
    def __init__(self, message="File contains no spectral data"):
        super().__init__(message)


def preprocess_spectrum(x_raw, y_raw, x_grid=None, n_bins=1800, wavenumber_min=400, wavenumber_max=4000):
    if x_grid is None:
        x_grid = np.linspace(wavenumber_min, wavenumber_max, n_bins)

    idx = np.argsort(x_raw)
    x_raw = x_raw[idx]
    y_raw = y_raw[idx]

    f = CubicSpline(x_raw, y_raw, extrapolate=False)
    y_interp = f(x_grid)

    mask = (x_grid >= x_raw.min()) & (x_grid <= x_raw.max())

    y_interp[mask] = np.clip(y_interp[mask], 0, None)
    y_interp[mask] = np.log1p(y_interp[mask])

    mean = y_interp[mask].mean()
    std = y_interp[mask].std()

    if std > 1e-6:
        y_interp[mask] = (y_interp[mask] - mean) / std
    else:
        y_interp[mask] = 0.0

    y_interp[~mask] = 0.0

    min_value = np.min(y_interp[mask])
    if min_value < 0.0:
        y_interp[mask] += np.abs(min_value)

    return y_interp.astype(np.float32), mask


def unit_conversion(full_path, n_bins=1800, wavenumber_min=400, wavenumber_max=4000):
    """
    Read a .jdx file and return the spectrum in wavenumbers and absorbance units.

    :param full_path: Path to the .jdx file
    :param n_bins: Number of points in the output grid
    :param wavenumber_min: Lower bound of the wavenumber grid (cm^-1)
    :param wavenumber_max: Upper bound of the wavenumber grid (cm^-1)
    :raises MissingSpectrumError: If the file contains no spectral data
    :return: (y_data, mask) as float32 numpy arrays
    """
    data = jcamp.jcamp_readfile(full_path)

    if 'data processing' in data and "NO SPECTRUM" in data['data processing']:
        raise MissingSpectrumError()

    if data['xunits'] != "MICROMETERS":
        x_data = data['x']
    else:
        x_data = 10000 / data['x']  # microns to wavenumbers

    if data['yunits'] == "TRANSMITTANCE":
        y_data = -1 * np.log10(data['y'] + nonzero_shift)  # transmittance to absorbance
    else:
        y_data = data['y']

    return preprocess_spectrum(x_data, y_data, n_bins=n_bins, wavenumber_min=wavenumber_min, wavenumber_max=wavenumber_max)


def make_hdf5_file(path, n_bins=1800):
    """Create an HDF5 file with the required datasets if they don't already exist."""
    with h5py.File(path, "a") as h5:
        if "spectra" not in h5:
            h5.create_dataset(
                "spectra",
                shape=(0, n_bins),
                maxshape=(None, n_bins),
                dtype="float32",
                chunks=(64, n_bins)
            )
            h5.create_dataset(
                "mask",
                shape=(0, n_bins),
                maxshape=(None, n_bins),
                dtype="bool",
                chunks=(64, n_bins)
            )
            h5.create_dataset(
                "selfies",
                shape=(0,),
                maxshape=(None,),
                dtype=h5py.string_dtype()
            )
            h5.create_dataset(
                "cas_numbers",
                shape=(0,),
                maxshape=(None,),
                dtype=h5py.string_dtype()
            )


def populate_hdf5_file(cursor, cas_number, selfies, download_link,
                       data_dir, h5_file, n_bins=1800, wavenumber_min=400, wavenumber_max=4000):
    """Process one molecule's IR spectrum and append it to the HDF5 file."""
    filename = download_link.split("JCAMP=")[-1].replace("&Index=0&Type=IR", ".jdx")
    spectra, mask = unit_conversion(
        os.path.join(data_dir, filename),
        n_bins=n_bins,
        wavenumber_min=wavenumber_min,
        wavenumber_max=wavenumber_max
    )

    with h5py.File(h5_file, "a") as h5:
        index = h5["spectra"].shape[0]

        h5["spectra"].resize(index + 1, axis=0)
        h5["mask"].resize(index + 1, axis=0)
        h5["selfies"].resize(index + 1, axis=0)
        h5["cas_numbers"].resize(index + 1, axis=0)

        h5["spectra"][index]      = spectra
        h5["mask"][index]         = mask
        h5["selfies"][index]      = selfies
        h5["cas_numbers"][index]  = cas_number

    cursor.execute("""
        UPDATE nist_molecules
        SET ir_processed       = 1,
            hdf5_index_selfies = ?,
            ir_error           = ?
        WHERE cas_number = ?
    """, (index, None, cas_number))