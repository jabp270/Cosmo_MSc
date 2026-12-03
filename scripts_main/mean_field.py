from pathlib import Path

import numpy as np
import healpy as hp

from src.core.paths import PathManager
from src.simulations.cmb_simulator import CmbSimulator
from src.lensing.lensing import CmbLensing
from src.pipeline.simulation_pipelines import pipeline_simulation

from src.simulations.config import (
    Config,
    CmbConfig,
    ForegroundConfig,
    NoiseConfig,
    InstrumentConfig,
    CleaningConfig,
    LensingConfig,
)

# Normalizacion de mean field
normalize = True

### Usa solamente CMB + mascara
def test_0() -> None:

    nside = 2048
    lmax = 3000

    rlmin = 100
    rlmax = 3000

    cmb_settings = CmbConfig(
        nside=nside,
        lmax=lmax,
        r=0.0,
        nsim=100,
        start_sim=1,
    )

    lensing_settings = LensingConfig(
        nside=nside,
        lmax=lmax,
        rlmin=rlmin,
        rlmax=rlmax,
        elmin=rlmin,
        elmax=rlmax,
        QDO=(True, True, True, True, True, False),
        nsim=100,
        start_sim=1,
        fwhm_out=0.0,
        Folder_name="mean_field",
    )

    config = Config(
        base_dir="outputs_main",
        cmb=cmb_settings,
        lensing=lensing_settings,
    )

    cmb = CmbSimulator(config)
    lensing = CmbLensing(config)

    #Cargar espectros
    powers = cmb.compute_cls(names=["unlensed_total", "lens_potential", "total"], overwrite=False)

    # Cargar máscara
    path_mask = "SO_maps/Mask_SO/my_mask.fits"

    mask = hp.read_map(path_mask)

    if hp.get_nside(mask) != nside:
        raise ValueError(f"Máscara nside={hp.get_nside(mask)}, pero se requiere nside={nside}")

    #Calcular mean field
    mean_field = lensing.cmb_mean_field(
        cl=powers,
        mask=mask,
        lmax=lmax,
        nside=nside,
        nsim=config.cmb.nsim,
        start_sim=config.cmb.start_sim,
        normalize=normalize,
    )

    # Guardar mean field
    output_dir = Path("outputs_main/products/Lensing reconstruction/Mean Field")

    output_dir.mkdir(parents=True, exist_ok=True,)

    output_file = output_dir / "cmb_mean_field.npz"

    np.savez_compressed(
        output_file,
        **mean_field,
    )

    print(f"[OK] Mean field guardado en: {output_file}")

# if __name__ == "__main__":
#     test_0()



### CMB + Foregrounds + Noise + Mask
def test_1() -> None:

    nside = 2048
    lmax = 3000

    rlmin = 200
    rlmax = 3000

    nsim = 60
    start_sim = 1000

    normalize = True
    reference_sim = 1

    freqs = [93, 145]

    # CMB configuration
    cmb_settings = CmbConfig(
        nside=nside,
        lmax=lmax,
        r=0.0,
        nsim=nsim,
        start_sim=start_sim,
    )

    # Foreground configuration
    foreground_settings = ForegroundConfig(
        models=["s1", "d1"],
        freq=freqs,
        nside=nside,
        lmax=lmax,
        nsim=nsim,
    )

    # Noise configuration
    noise_settings = NoiseConfig(
        model="white",
        experiment="SO_LAT",
        freq=freqs,
        noise_t=[8.0, 10.0],
        noise_p=np.array([8.0, 10.0]) * np.sqrt(2),
        nside=nside,
        lmax=lmax,
        nsim=nsim,
    )

    # Instrument configuration
    instrument_settings = InstrumentConfig(
        frequency=freqs,
        depth_I=noise_settings.noise_t,
        depth_P=noise_settings.noise_p,
        fwhm=np.array([2.2, 1.4]),
        channels_tags=["f093", "f145"],
        beams="gaussian",
    )

    # Cleaning configuration
    cleaning_settings = CleaningConfig(
        freq=freqs,
        fwhm_arcmin=np.array([2.2, 1.4]),
        fwhm_out=7.4,
        lmax=lmax,
        nside=nside,
        instrument=instrument_settings,
        path_outputs=Path("outputs_main/products/component_separation"),
        compsep=[
            {
                "method": "ilc",
                "domain": "pixel",
                "component_out": "cmb",
            }
        ],
        bring_to_common_resolution=False,
        pixel_window_in=True,
        pixel_window_out=False,
        save_compsep_products=False,
        mask_observations="SO_maps/Mask_SO/my_mask.fits",
        mask_covariance=None,
        leakage_correction=None,
        data_type="maps",
        field_in="TQU",
        field_out="TQU",
    )

    # Lensing configuration
    lensing_settings = LensingConfig(
        nside=nside,
        lmax=lmax,
        rlmin=rlmin,
        rlmax=rlmax,
        elmin=100,
        elmax=rlmax,
        QDO=(True, True, True, True, True, False),
        nsim=nsim,
        start_sim=start_sim,
        fwhm_out=7.4,
        Folder_name="mean_field",
    )

    # Global configuration
    config = Config(
        base_dir="outputs_main",
        cmb=cmb_settings,
        foreground=foreground_settings,
        noise=noise_settings,
        cleaning=cleaning_settings,
        lensing=lensing_settings,
    )

    # Class instances
    paths = PathManager(config.base_dir)
    sim_pipe = pipeline_simulation(config)
    lensing = CmbLensing(config)

    # Fiducial CMB spectra
    powers = sim_pipe.cmb.compute_cls(
        names=["unlensed_total", "lens_potential", "total"],
        overwrite=False
    )

    cls = (powers["unlensed_total"], powers["lens_potential"])

    FC = powers["total"][:rlmax + 1, :4].T

    # Load observation mask
    mask = hp.read_map(cleaning_settings.mask_observations, nest=False)

    if hp.get_nside(mask) != nside:
        raise ValueError("Incompatible mask NSIDE.")

    # Compute frequency-dependent mean field
    mean_field = lensing.observed_mean_field(
        sim_pipe=sim_pipe,
        cls=cls,
        FC=FC,
        mask=mask,
        nsim=nsim,
        start_sim=start_sim,
        normalize=normalize,
    )

    # Mean field output directory
    output_dir = Path(
        "outputs_main/products/Lensing reconstruction/Mean Field"
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    # Save individual frequency mean fields
    for freq in freqs:

        output_file = output_dir / f"mean_field_freq_{freq}.npz"

        np.savez_compressed(output_file, **mean_field[freq])

        print(f"[OK] Mean field saved: {output_file}")

    # Load analytic reconstruction noise from Chen pipeline
    lens_dir = paths.cmb_lensing_dir(
        estimator="Chen_reconstruction"
    )

    N0 = {}

    for freq in freqs:

        norm_path = lens_dir / f"potential_norm_{reference_sim}_freq_{freq}.npz"

        with np.load(norm_path) as data:
            N0[freq] = data["AgMV"]

    # Combine frequency-dependent MV mean fields
    mf_mv = {freq: mean_field[freq]["MV"] for freq in freqs}

    mf_combined = lensing.combine_frequency_reconstructions(glm=mf_mv, N0=N0)

    # Save combined mean field
    output_file = output_dir / f"mean_field_multifreq_sim_{reference_sim}.npz"

    np.savez_compressed(output_file, MV=mf_combined)

    print(f"[OK] Combined mean field saved: {output_file}")


if __name__ == "__main__":
    test_1()