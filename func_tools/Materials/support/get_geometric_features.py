import os
import numpy as np
import pandas as pd
import subprocess
from func_tools.Materials.support import *

def get_geometric_features(cif_file_path: str, geo_features_list):
    featurization_directory, cif_file = os.path.split(cif_file_path)
    featurization_directory = "TempFiles/adsorption_stability_temp_data/"
    # Create 'geometric' directory (if it doesn't exist)
    geometric_path = os.path.join(featurization_directory, 'geometric')
    os.makedirs(geometric_path, exist_ok=True)

    primitive_cif_path = os.path.join(featurization_directory, 'primitive', cif_file)
    basename = os.path.basename(primitive_cif_path).strip('.cif')

    geo_dict = {key: np.nan for key in geo_features_list}
    geo_dict['name'] = basename
    geo_dict['refcode'] = basename.split('_')[0]
    geo_dict['cif_file'] = cif_file
    

    cmd1 = f"{zeopp_executable} -ha -res {geometric_path}/{basename}_pd.txt {primitive_cif_path}"
    cmd2 = f"{zeopp_executable} -sa 1.86 1.86 10000 {geometric_path}/{basename}_sa.txt {primitive_cif_path}"
    cmd3 = f"{zeopp_executable} -ha -vol 1.86 1.86 10000 {geometric_path}/{basename}_av.txt {primitive_cif_path}"
    cmd4 = f"{zeopp_executable} -volpo 1.86 1.86 10000 {geometric_path}/{basename}_pov.txt {primitive_cif_path}"
    
    
    subprocess.run(cmd1, shell=True)
    subprocess.run(cmd2, shell=True)
    subprocess.run(cmd3, shell=True)
    subprocess.run(cmd4, shell=True)


    if (os.path.exists(featurization_directory+'geometric/'+str(basename)+'_pd.txt') and 
        os.path.exists(featurization_directory+'geometric/'+str(basename)+'_sa.txt') and
        os.path.exists(featurization_directory+'geometric/'+str(basename)+'_av.txt') and
        os.path.exists(featurization_directory+'geometric/'+str(basename)+'_pov.txt')):
        
        with open(featurization_directory+'geometric/'+str(basename)+'_pd.txt') as f:
            pore_diameter_data = f.readlines()
            for row in pore_diameter_data:
                largest_included_sphere = float(row.split()[1]) # largest included sphere
                largest_free_sphere = float(row.split()[2]) # largest free sphere
                largest_included_sphere_along_free_sphere_path = float(row.split()[3]) # largest included sphere along free sphere path
        with open(featurization_directory+'/geometric/'+str(basename)+'_sa.txt') as f:
            surface_area_data = f.readlines()
            for i, row in enumerate(surface_area_data):
                if i == 0:
                    unit_cell_volume = float(row.split('Unitcell_volume:')[1].split()[0]) # unit cell volume
                    crystal_density = float(row.split('Unitcell_volume:')[1].split()[0]) # crystal density
                    VSA = float(row.split('ASA_m^2/cm^3:')[1].split()[0]) # volumetric surface area
                    GSA = float(row.split('ASA_m^2/g:')[1].split()[0]) # gravimetric surface area
        with open(featurization_directory+'geometric/'+str(basename)+'_pov.txt') as f:
            pore_volume_data = f.readlines()
            for i, row in enumerate(pore_volume_data):
                if i == 0:
                    density = float(row.split('Density:')[1].split()[0])
                    POAV = float(row.split('POAV_A^3:')[1].split()[0]) # Probe accessible pore volume
                    PONAV = float(row.split('PONAV_A^3:')[1].split()[0]) # Probe non-accessible probe volume
                    GPOAV = float(row.split('POAV_cm^3/g:')[1].split()[0])
                    GPONAV = float(row.split('PONAV_cm^3/g:')[1].split()[0])
                    POAV_volume_fraction = float(row.split('POAV_Volume_fraction:')[1].split()[0]) # probe accessible volume fraction
                    PONAV_volume_fraction = float(row.split('PONAV_Volume_fraction:')[1].split()[0]) # probe non accessible volume fraction
                    VPOV = POAV_volume_fraction+PONAV_volume_fraction
                    GPOV = VPOV/density
        # 填充 geo_dict
        geo_dict = {'name':basename,'refcode':basename.split('_')[0], 'cif_file':cif_file, 'Di':largest_included_sphere, 'Df': largest_free_sphere, 'Dif': largest_included_sphere_along_free_sphere_path,
            'rho': crystal_density, 'VSA':VSA, 'GSA': GSA, 'VPOV': VPOV, 'GPOV':GPOV, 'POAV_vol_frac':POAV_volume_fraction,
            'PONAV_vol_frac':PONAV_volume_fraction, 'GPOAV':GPOAV,'GPONAV':GPONAV,'POAV':POAV,'PONAV':PONAV}
    else:
        print(f"{basename}: Not all required geometric files are available.")

    return geo_dict
