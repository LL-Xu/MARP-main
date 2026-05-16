import os
from pathlib import Path
from matplotlib import pyplot as plt
import json
import requests
import re

def mof_to_smiles(cif_files: str, base_path) -> str:
    """
    Convert multiple MOF materials into SMILES representations and return the results in Markdown table format.

    Args:
        cif_files (str): Comma-separated file names of the mof materials.
    
    Return:
        str: A string containing a Markdown table with the names, SMILES, and status of MOF materials.
    """
    cif_file_names = [name.strip() for name in cif_files.split(',')]
    results = []
    
    # print(f"base_path in fun:{base_path}")
    markdown_table = "| Name | SMILES | Status |\n"
    markdown_table += "|------|--------|--------|\n"

    for cif_file_name in cif_file_names:
        if not cif_file_name.endswith('.cif'):
            cif_file_name += '.cif'
        
        cif_file_path = os.path.join(base_path, cif_file_name)
        
        result = {"Name": Path(cif_file_name).stem, "SMILES": "", "Status": ""}

        if not os.path.exists(cif_file_path):
            result["Status"] = "File not found"
            results.append(result)
            markdown_table += f"| {result['Name']} | {result['SMILES']} | {result['Status']} |\n"
            continue

        try:
            mof = MOF.from_cif(cif_file_path)
            fragments = mof.fragment()
            
            if not fragments or not fragments.linkers:
                result["Status"] = "No linkers found"
            else:
                result["SMILES"] = fragments.linkers[0].smiles
                result["Status"] = "Success"

        except Exception as e:
            result["Status"] = f"Error: {e}"

        markdown_table += f"| {result['Name']} | {result['SMILES']} | {result['Status']} |\n"
        results.append(result)
    
    return markdown_table