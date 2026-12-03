from pathlib import Path

import numpy as np
import healpy as hp

from src.core.paths import PathManager
from src.simulations.cmb_simulator import CmbSimulator
from src.filtering.wiener import WienerFilter
from src.lensing.lensing import CmbLensing
from src.pipeline.simulation_pipelines import pipeline_simulation

from src.simulations.config import (
    Config,
    CmbConfig,
    ForegroundConfig,
    NoiseConfig,
    CleaningConfig,
    InstrumentConfig,
    LensingConfig,
)

# Path fiducial Cl's
fid_cl_dir = Path("outputs_main/simulations/cmb/cls/r_0.00000/lmax_3000.npz")


cmb_settings = CmbConfig(
    nside=2048, #2048 1024 512
    lmax=3000,  #3000 2048 1024
    r=0.00,
    nsim=1,
)

foreground_settings = ForegroundConfig(
    models=["s1", "d1"], #["s6", "d11"],
    freq=[93, 145], #[27, 39, 93, 145, 225, 280], 
    nside=2048,
    lmax=3000,
    nsim=1,
)

noise_settings = NoiseConfig(
    model="white",
    experiment="SO_LAT",
    freq=[93, 145], #[27, 39, 93, 145, 225, 280], 
    noise_t=[8.0,10], #[71,36,8.0,10,22,54],
    noise_p=np.array(np.array([8.0,10]))*np.sqrt(2), #np.array(np.array([71,36,8.0,10,22,54]))*np.sqrt(2),
    nside=2048,
    lmax=3000,
    nsim=1,
)

instrument_settings = InstrumentConfig(
    frequency=noise_settings.freq,
    depth_I=noise_settings.noise_t,
    depth_P=noise_settings.noise_p,
    fwhm=np.array([2.2, 1.4]), #np.array([7.4, 5.1, 2.2, 1.4, 1.0, 0.9]),
    channels_tags=["f093","f145"], #["f027","f039","f093","f145","f225","f280"],
    beams="gaussian",
    )

cleaning_settings = CleaningConfig(
    freq=[93, 145], #[27, 39, 93, 145, 225, 280],

    fwhm_arcmin=np.array([2.2, 1.4]), #np.array([7.4, 5.1, 2.2, 1.4, 1.0, 0.9]),

    fwhm_out=7.4,

    lmax=3000,
    nside=2048,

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

    save_compsep_products=True,

    mask_observations= "SO_maps/Mask_SO/my_mask.fits", #"SO_maps/Mask_SO/LAT_a5.0deg.fits",
    mask_covariance= None,
    leakage_correction=None, 

    data_type="maps",
    field_in="TQU",
    field_out="TQU",

)

lensing_settings = LensingConfig(
    nside=2048,
    lmax=3000,
    rlmin=100,
    rlmax=3000,
    elmin=100,
    elmax=3000,
    QDO=(True, True, True, True, True, False),
    nsim=1,
    start_sim=1,

    fwhm_out = 7.4,
    Folder_name="Chen_reconstruction"
)

config = Config(
    base_dir="outputs_main",
    cmb=cmb_settings,
    foreground=foreground_settings,
    noise = noise_settings,
    cleaning = cleaning_settings,
    lensing=lensing_settings
)

# -------------- PATHS -----------------
paths = PathManager(config.base_dir)

sim_pipe = pipeline_simulation(config)

# instancia de CMBsimulator
simulator = CmbSimulator(config)

powers = simulator.compute_cls(
    names=[
        "total",
        "unlensed_total",
        "lens_potential",
        "tensor",
        "unlensed_scalar"
    ],
)

cl_unl = powers["unlensed_total"]

cl_phi = powers["lens_potential"]

cl_len = powers["total"]

cls = (cl_unl, cl_phi)

# instancia de wiener filter
filter = WienerFilter(config.wiener)

# Instancia de CmbLensing
lensing = CmbLensing(config)


# -------------- PIPELINES -----------------

### PIPELINE 1 ###
# Component separation -> lensing reconstruction

def main() -> None:

    # fiducial spectra.
    cl_fid = np.load(fid_cl_dir)["total"] #(ells, 4) ?????

    for sim in range(lensing_settings.start_sim, lensing_settings.start_sim + lensing_settings.nsim):

        maps_clean = sim_pipe.obs_maps(cl=cl_fid, sim=sim, save=False, overwrite=False, mask_tag=None) #"LAT_a5.0deg"

        # Observed Cls
        Cl_obs = hp.anafast(maps_clean.total[0], maps_clean.total[0], nspec=4, lmax=config.lensing.lmax, pol=True) #(4,)
        
        # Noise spectra (Here we can include a effective noise spectra)
        nl_signal = None 

        # Instancia de Wieneer filter
        #filter = filter.harmonic_filters()

        ##### ESTO ES TEMPORAL HASTA SABER BIEN QUE PONER EN RESIDUAL_NL #####
        CI_filt = np.zeros((3, config.lensing.lmax + 1))

        CI_filt[:, config.lensing.rlmin:] = (1.0 / cl_fid[config.lensing.rlmin:,:3].T)

        print(CI_filt.shape)

        # Cinverse filter
        # CI_filt = filter.harmonic_filters(signal_cl= cl_fid, residual_nl=nl_signal)["Cinv"]

        alm_obs = hp.map2alm(maps_clean.total[0], lmax=config.lensing.lmax, pol=True) #(3, Npix)

        for i, name in enumerate(["T", "E", "B"]):
            print(
                name,
                "shape =", alm_obs[i].shape,
                "dtype =", alm_obs[i].dtype,
                "max =", np.max(np.abs(alm_obs[i])),
                "mean =", np.mean(np.abs(alm_obs[i])),
                "nonzero =", np.count_nonzero(alm_obs[i]),
                "finite =", np.all(np.isfinite(alm_obs[i])),
            )

        del maps_clean

        alm_CI = filter.apply_harmonic(alms=alm_obs, transfer=CI_filt)

        for i, name in enumerate(["T", "E", "B"]):
            print(
                name,
                "shape =", alm_CI[i].shape,
                "dtype =", alm_CI[i].dtype,
                "max =", np.max(np.abs(alm_CI[i])),
                "mean =", np.mean(np.abs(alm_CI[i])),
                "nonzero =", np.count_nonzero(alm_CI[i]),
                "finite =", np.all(np.isfinite(alm_CI[i])),
            )

        reconstruction = lensing.QE_reconstruct_one(FC=[cl_fid[:,0], cl_fid[:,1], cl_fid[:,2], cl_fid[:,3]], OC=Cl_obs, alms_CI=alm_CI)

        lensing.save_reconstruction(rec=reconstruction, sim=sim)

# if __name__ == "__main__":
#     main()


### PIPELINE 2 ###
# Observate maps -> lensing reconstruction
# arXiv: 2502.18790v3 
def chen_pipeline() -> None:

    # Multipoles to computes QE
    rlmin = lensing_settings.rlmin
    rlmax = lensing_settings.rlmax

    # Frequencies
    freqs = foreground_settings.freq

    # Fiducial Cl
    FC = cl_len.T #(4, ells)

    # load the mask
    path_mask = cleaning_settings.mask_observations
    mask = hp.read_map(path_mask)

    for sim in range(lensing_settings.start_sim, lensing_settings.start_sim + lensing_settings.nsim):

        obs_maps = sim_pipe.generate_observed_maps(cls=cls, sim=sim, save=False, overwrite=False, mask=None, deconvolve=True)

        glm = {}
        N0 = {}

        for freq in freqs:

            # Observed deconvolved spectra full-sky
            OC = hp.anafast(obs_maps[freq], lmax=rlmax, pol=True, nspec=4) #(4, ells)

            # Apply mask and compute masked alms
            obs_maps[freq] *= mask[None, :] 

            # alm for each freq
            alm_obs = hp.map2alm(obs_maps[freq], lmax=rlmax, pol=True)

            # Inverse variance filters
            CI_filt = np.zeros((3, rlmax + 1))

            np.divide(1.0, OC[:3, rlmin:], out=CI_filt[:, rlmin:], where=OC[:3, rlmin:] > 0)

            # Apply harmonic filtering in one freq
            alm_CI = filter.apply_harmonic(alms=alm_obs, transfer=CI_filt)

            # QE reconstruction of one freq
            reconstruction = lensing.QE_reconstruct_one(FC=FC, OC=OC, alms_CI=alm_CI)

            # Store MV reconstruction
            glm[freq] = reconstruction["glm"]["MV"]

            # Store analytic reconstruction noise
            N0[freq] = reconstruction["Ag"][5, :]

            # Save reconstruction
            lensing.save_reconstruction(rec=reconstruction, sim=sim, freq=freq)
        
        # Combine frequency reconstructions
        glm_mv = lensing.combine_frequency_reconstructions(glm=glm, N0=N0)

        # Save reconstruction
        lensing.save_multifrequency_reconstruction(glm_mv=glm_mv,sim=sim)

if __name__ == "__main__":
    chen_pipeline()