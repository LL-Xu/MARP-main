"""
Tools module - DFT calculation, ML modeling, prediction and analysis
"""

import os
import json
import subprocess
import pandas as pd
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
import torch
from ase.io import read, write
from ase.optimize import BFGS


class DFTCalculator:
    """DFT Calculator Tool"""
    
    def __init__(self, calculator_type: str = "orb", device: str = "cuda"):
        """
        Initialize DFT calculator
        
        Args:
            calculator_type: Calculator type ('orb', 'nequip', etc.)
            device: Computing device ('cuda', 'cpu')
        """
        self.calculator_type = calculator_type
        self.device = device
        self.calculator = None
        self._initialize_calculator()
    
    def _initialize_calculator(self):
        """Initialize calculator"""
        from matd.calculator import build_calculator
        
        if self.calculator_type == "orb":
            calculator_wrapper = build_calculator(
                kind='orb',
                model='orb_v3_direct_inf_omat',
                device=self.device
            )
            self.calculator = calculator_wrapper._ase_calculator
        else:
            raise ValueError(f"Unsupported calculator type: {self.calculator_type}")
    
    def optimize_structure(self, structure_path: str, 
                          fmax: float = 0.01) -> Tuple[Any, np.ndarray, float]:
        """
        Optimize structure
        
        Args:
            structure_path: Structure file path
            fmax: Force convergence criterion
            
        Returns:
            (Optimized atoms object, forces, energy)
        """
        atoms = read(structure_path, format='vasp')
        atoms.calc = self.calculator
        
        optimizer = BFGS(atoms, logfile=None)
        optimizer.run(fmax=fmax)
        
        forces = atoms.get_forces()
        energy = atoms.get_potential_energy()
        
        return atoms, forces, energy
    
    def calculate_properties(self, structure_path: str, 
                            properties: List[str] = None) -> Dict[str, float]:
        """
        Calculate material properties
        
        Args:
            structure_path: Structure file path
            properties: List of properties to calculate
            
        Returns:
            Properties dictionary
        """
        if properties is None:
            properties = ['energy', 'forces']
        
        atoms, forces, energy = self.optimize_structure(structure_path)
        
        result = {
            'energy': energy,
            'max_force': np.max(np.abs(forces)),
            'rms_force': np.sqrt(np.mean(forces**2))
        }
        
        return result
    
    def batch_calculate(self, structure_paths: List[str], 
                       output_file: str = None) -> pd.DataFrame:
        """
        Batch calculation
        
        Args:
            structure_paths: List of structure file paths
            output_file: Output file path
            
        Returns:
            Results DataFrame
        """
        results = []
        
        for i, path in enumerate(structure_paths):
            print(f"Calculation progress: {i+1}/{len(structure_paths)} - {os.path.basename(path)}")
            
            try:
                props = self.calculate_properties(path)
                result = {
                    'structure': os.path.basename(path),
                    'path': path,
                    **props
                }
                results.append(result)
            except Exception as e:
                print(f"  Error: {str(e)}")
                results.append({
                    'structure': os.path.basename(path),
                    'path': path,
                    'error': str(e)
                })
        
        df = pd.DataFrame(results)
        
        if output_file:
            df.to_csv(output_file, index=False)
            print(f"Results saved to: {output_file}")
        
        return df


class EquivariantNNTrainer:
    """Equivariant Neural Network Trainer"""
    
    def __init__(self, model_config: Dict[str, Any] = None):
        """
        Initialize trainer
        
        Args:
            model_config: Model configuration
        """
        self.model_config = model_config or self._default_config()
        self.model = None
        self.train_history = {
            'train_loss': [],
            'val_loss': [],
            'epoch': []
        }
    
    def _default_config(self) -> Dict[str, Any]:
        """Default model configuration"""
        return {
            'hidden_dim': 128,
            'num_layers': 4,
            'lmax': 2,
            'num_basis': 10,
            'learning_rate': 0.001,
            'batch_size': 32,
            'epochs': 100,
            'patience': 20
        }
    
    def prepare_data(self, data_file: str, 
                    scalar_columns: List[str],
                    target_column: str,
                    train_ratio: float = 0.8) -> Tuple[Any, Any, Any, Any]:
        """
        Prepare training data
        
        Args:
            data_file: Data file path
            scalar_columns: Scalar feature columns
            target_column: Target column
            train_ratio: Training split ratio
            
        Returns:
            (Train features, train labels, val features, val labels)
        """
        df = pd.read_csv(data_file)
        df.dropna(subset=scalar_columns + [target_column], inplace=True)
        
        # Data type conversion
        for col in scalar_columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        df[target_column] = pd.to_numeric(df[target_column], errors='coerce')
        
        # Drop NaN values after conversion
        df.dropna(subset=scalar_columns + [target_column], inplace=True)
        
        # Split training and validation sets
        train_size = int(len(df) * train_ratio)
        train_df = df.iloc[:train_size]
        val_df = df.iloc[train_size:]
        
        X_train = train_df[scalar_columns].values.astype(np.float32)
        y_train = train_df[target_column].values.astype(np.float32)
        X_val = val_df[scalar_columns].values.astype(np.float32)
        y_val = val_df[target_column].values.astype(np.float32)
        
        return X_train, y_train, X_val, y_val
    
    def train(self, X_train: np.ndarray, y_train: np.ndarray,
             X_val: np.ndarray, y_val: np.ndarray,
             save_path: str = None) -> Dict[str, Any]:
        """
        Train model
        
        Args:
            X_train: Training features
            y_train: Training labels
            X_val: Validation features
            y_val: Validation labels
            save_path: Model save path
            
        Returns:
            Training info
        """
        # Simplified implementation; actual model should use the full version from test.ipynb
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
        
        print("Starting model training...")
        self.model = RandomForestRegressor(
            n_estimators=100,
            random_state=42,
            n_jobs=-1
        )
        
        self.model.fit(X_train, y_train)
        
        # Evaluation
        y_pred_train = self.model.predict(X_train)
        y_pred_val = self.model.predict(X_val)
        
        train_mae = mean_absolute_error(y_train, y_pred_train)
        train_rmse = np.sqrt(mean_squared_error(y_train, y_pred_train))
        train_r2 = r2_score(y_train, y_pred_train)
        
        val_mae = mean_absolute_error(y_val, y_pred_val)
        val_rmse = np.sqrt(mean_squared_error(y_val, y_pred_val))
        val_r2 = r2_score(y_val, y_pred_val)
        
        print(f"Training set - MAE: {train_mae:.4f}, RMSE: {train_rmse:.4f}, R²: {train_r2:.4f}")
        print(f"Validation set - MAE: {val_mae:.4f}, RMSE: {val_rmse:.4f}, R²: {val_r2:.4f}")
        
        # Save model
        if save_path:
            import joblib
            joblib.dump(self.model, save_path)
            print(f"Model saved to: {save_path}")
        
        return {
            'train_mae': train_mae,
            'train_rmse': train_rmse,
            'train_r2': train_r2,
            'val_mae': val_mae,
            'val_rmse': val_rmse,
            'val_r2': val_r2,
            'model_path': save_path
        }


class PropertyPredictor:
    """Material Property Predictor"""
    
    def __init__(self, model_path: str = None):
        """
        Initialize predictor
        
        Args:
            model_path: Model file path
        """
        self.model_path = model_path
        self.model = None
        if model_path and os.path.exists(model_path):
            self.load_model(model_path)
    
    def load_model(self, model_path: str):
        """Load model"""
        import joblib
        self.model = joblib.load(model_path)
        self.model_path = model_path
        print(f"Model loaded: {model_path}")
    
    def predict(self, X: np.ndarray) -> np.ndarray:
        """
        Predict
        
        Args:
            X: Input features
            
        Returns:
            Prediction results
        """
        if self.model is None:
            raise ValueError("Model not loaded")
        
        return self.model.predict(X)
    
    def predict_from_file(self, data_file: str, 
                         scalar_columns: List[str],
                         output_file: str = None) -> pd.DataFrame:
        """
        Predict from file
        
        Args:
            data_file: Data file
            scalar_columns: Feature columns
            output_file: Output file
            
        Returns:
            Prediction results DataFrame
        """
        df = pd.read_csv(data_file)
        
        # Data type conversion
        for col in scalar_columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # DeleteNaNvalue
        df_clean = df.dropna(subset=scalar_columns).copy()
        
        X = df_clean[scalar_columns].values.astype(np.float32)
        predictions = self.predict(X)
        
        df_clean['predicted_property'] = predictions
        
        if output_file:
            df_clean.to_csv(output_file, index=False)
            print(f"Prediction results saved to: {output_file}")
        
        return df_clean


class ResultAnalyzer:
    """Result Analyzer"""
    
    @staticmethod
    def rank_materials(df: pd.DataFrame, 
                      property_column: str,
                      ascending: bool = True,
                      top_n: int = 10) -> pd.DataFrame:
        """
        Rank materials
        
        Args:
            df: Data DataFrame
            property_column: Property column to sort by
            ascending: Ascending order
            top_n: Return top N
            
        Returns:
            Sorted DataFrame
        """
        ranked = df.sort_values(by=property_column, ascending=ascending)
        return ranked.head(top_n)
    
    @staticmethod
    def analyze_distribution(df: pd.DataFrame, 
                           column: str) -> Dict[str, float]:
        """
        Analyze distribution
        
        Args:
            df: Data DataFrame
            column: Columns to analyze
            
        Returns:
            Statistics
        """
        data = df[column].dropna()
        
        return {
            'count': len(data),
            'mean': float(data.mean()),
            'std': float(data.std()),
            'min': float(data.min()),
            'max': float(data.max()),
            'median': float(data.median()),
            'q25': float(data.quantile(0.25)),
            'q75': float(data.quantile(0.75))
        }
    
    @staticmethod
    def filter_top_candidates(df: pd.DataFrame,
                             criteria: Dict[str, Tuple[str, float]],
                             top_n: int = 20) -> pd.DataFrame:
        """
        Filter candidate materials by multiple criteria
        
        Args:
            df: Data DataFrame
            criteria: Filter criteria dictionary {column name: (operator, threshold)}
                     operator: '<', '>', '<=', '>=', '=='
            top_n: Return count
            
        Returns:
            Filtered DataFrame
        """
        filtered = df.copy()
        
        for column, (op, threshold) in criteria.items():
            if op == '<':
                filtered = filtered[filtered[column] < threshold]
            elif op == '>':
                filtered = filtered[filtered[column] > threshold]
            elif op == '<=':
                filtered = filtered[filtered[column] <= threshold]
            elif op == '>=':
                filtered = filtered[filtered[column] >= threshold]
            elif op == '==':
                filtered = filtered[filtered[column] == threshold]
        
        return filtered.head(top_n)
    
    @staticmethod
    def generate_summary_report(df: pd.DataFrame, 
                               analysis_columns: List[str]) -> Dict[str, Any]:
        """
        Generate summary report
        
        Args:
            df: Data DataFrame
            analysis_columns: Columns to analyze
            
        Returns:
            Summary info
        """
        report = {
            'total_materials': len(df),
            'columns_analyzed': analysis_columns,
            'statistics': {}
        }
        
        for col in analysis_columns:
            if col in df.columns:
                report['statistics'][col] = ResultAnalyzer.analyze_distribution(df, col)
        
        return report


# ============================================================================
# Callable tool functions - for LLM/Agent invocation
# ============================================================================

def tool_dft_calculate_properties(structure_path: str, 
                                   calculator_type: str = "orb",
                                   device: str = "cuda") -> Dict[str, Any]:
    """
    DFT material property calculation
    
    Args:
        structure_path: Structure file path (POSCAR format)
        calculator_type: Calculator type, default 'orb'
        device: Computing device, 'cuda' or 'cpu'
        
    Returns:
        Dictionary containing energy, forces and other properties
    """
    calculator = DFTCalculator(calculator_type=calculator_type, device=device)
    return calculator.calculate_properties(structure_path)


def tool_dft_batch_calculate(structure_paths: List[str],
                             output_file: str = None,
                             calculator_type: str = "orb",
                             device: str = "cuda") -> Dict[str, Any]:
    """
    Batch DFT calculation
    
    Args:
        structure_paths: List of structure file paths
        output_file: Output CSV file path (optional)
        calculator_type: Calculator type
        device: Computing device
        
    Returns:
        Dictionary containing results DataFrame and statistics
    """
    calculator = DFTCalculator(calculator_type=calculator_type, device=device)
    df = calculator.batch_calculate(structure_paths, output_file)
    return {
        'results_df': df,
        'total_calculated': len(df),
        'output_file': output_file
    }


def tool_train_ml_model(data_file: str,
                       scalar_columns: List[str],
                       target_column: str,
                       save_path: str = "trained_model.pkl",
                       train_ratio: float = 0.8) -> Dict[str, Any]:
    """
    Train machine learning model
    
    Args:
        data_file: Training data CSV file path
        scalar_columns: List of feature column names
        target_column: Target column name
        save_path: Model save path
        train_ratio: Training split ratio (0-1)
        
    Returns:
        Dictionary containing training metrics (MAE, RMSE, R²)
    """
    trainer = EquivariantNNTrainer()
    X_train, y_train, X_val, y_val = trainer.prepare_data(
        data_file, scalar_columns, target_column, train_ratio
    )
    results = trainer.train(X_train, y_train, X_val, y_val, save_path)
    return results


def tool_predict_properties(model_path: str,
                           data_file: str,
                           scalar_columns: List[str],
                           output_file: str = "predictions.csv") -> Dict[str, Any]:
    """
    Predict material properties using trained model
    
    Args:
        model_path: Model file path
        data_file: Data CSV file for prediction
        scalar_columns: List of feature column names
        output_file: Prediction output file path
        
    Returns:
        Dictionary containing prediction statistics
    """
    predictor = PropertyPredictor(model_path)
    df = predictor.predict_from_file(data_file, scalar_columns, output_file)
    
    return {
        'total_predicted': len(df),
        'output_file': output_file,
        'predicted_mean': float(df['predicted_property'].mean()),
        'predicted_std': float(df['predicted_property'].std()),
        'predicted_min': float(df['predicted_property'].min()),
        'predicted_max': float(df['predicted_property'].max())
    }


def tool_rank_materials(data_file: str,
                       property_column: str,
                       ascending: bool = True,
                       top_n: int = 20,
                       output_file: str = None) -> Dict[str, Any]:
    """
    Rank materials by property and return top N
    
    Args:
        data_file: Data CSV file path
        property_column: Column name to sort by
        ascending: Ascending (True=smallest first, False=largest first)
        top_n: Return top N
        output_file: Output file path (optional)
        
    Returns:
        Dictionary containing sorted results and statistics
    """
    df = pd.read_csv(data_file)
    analyzer = ResultAnalyzer()
    top_df = analyzer.rank_materials(df, property_column, ascending, top_n)
    
    if output_file:
        top_df.to_csv(output_file, index=False)
    
    return {
        'top_materials': top_df.to_dict('records'),
        'total_screened': len(df),
        'top_n': top_n,
        'output_file': output_file
    }


def tool_filter_candidates(data_file: str,
                          criteria: Dict[str, Tuple[str, float]],
                          top_n: int = 20,
                          output_file: str = None) -> Dict[str, Any]:
    """
    Filter candidate materials by multiple criteria
    
    Args:
        data_file: Data CSV file path
        criteria: Filter criteria {column name: (operator, threshold)}
                 For example: {"ηOER": ("<", 0.5), "ηORR": ("<", 0.5)}
        top_n: Return count
        output_file: Output file path (optional)
        
    Returns:
        Dictionary containing filtered results
    """
    df = pd.read_csv(data_file)
    analyzer = ResultAnalyzer()
    filtered_df = analyzer.filter_top_candidates(df, criteria, top_n)
    
    if output_file:
        filtered_df.to_csv(output_file, index=False)
    
    return {
        'filtered_materials': filtered_df.to_dict('records'),
        'total_input': len(df),
        'total_filtered': len(filtered_df),
        'criteria': criteria,
        'output_file': output_file
    }


def tool_analyze_distribution(data_file: str,
                             column: str) -> Dict[str, float]:
    """
    Analyze statistical distribution of data column
    
    Args:
        data_file: Data CSV file path
        column: Column name to analyze
        
    Returns:
        Statistics dict (count, mean, std, min, max, median, q25, q75)
    """
    df = pd.read_csv(data_file)
    analyzer = ResultAnalyzer()
    return analyzer.analyze_distribution(df, column)


def tool_generate_summary_report(data_file: str,
                                analysis_columns: List[str],
                                output_file: str = None) -> Dict[str, Any]:
    """
    Generate data summary report
    
    Args:
        data_file: Data CSV file path
        analysis_columns: List of column names to analyze
        output_file: Report output file path (optional, JSON format)
        
    Returns:
        Complete summary report dictionary
    """
    df = pd.read_csv(data_file)
    analyzer = ResultAnalyzer()
    report = analyzer.generate_summary_report(df, analysis_columns)
    
    if output_file:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    
    return report


# ============================================================================
# Tool definition metadata - for LLM reading and understanding
# ============================================================================

TOOL_DEFINITIONS = {
    "tool_dft_calculate_properties": {
        "name": "tool_dft_calculate_properties",
        "description": "Calculate properties of a single material structure using DFT calculator (ORB model), including energy, forces, etc.",
        "category": "DFT Calculation",
        "inputs": {
            "structure_path": {
                "type": "str",
                "required": True,
                "description": "Material structure file path, POSCAR or VASP format"
            },
            "calculator_type": {
                "type": "str",
                "required": False,
                "default": "orb",
                "description": "Calculator type, currently supports 'orb'"
            },
            "device": {
                "type": "str",
                "required": False,
                "default": "cuda",
                "description": "Computing device, 'cuda' for GPU, 'cpu' for CPU"
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Dict containing energy, max_force, rms_force"
        },
        "example": {
            "input": {
                "structure_path": "./structure/Fe-Co-POSCAR",
                "calculator_type": "orb",
                "device": "cuda"
            },
            "output": {
                "energy": -125.34,
                "max_force": 0.02,
                "rms_force": 0.01
            }
        }
    },
    
    "tool_dft_batch_calculate": {
        "name": "tool_dft_batch_calculate",
        "description": "Batch DFT property calculation for multiple structures, auto-generates CSV output",
        "category": "DFT Calculation",
        "inputs": {
            "structure_paths": {
                "type": "List[str]",
                "required": True,
                "description": "List of structure file paths"
            },
            "output_file": {
                "type": "str",
                "required": False,
                "default": None,
                "description": "Output CSV file path"
            },
            "calculator_type": {
                "type": "str",
                "required": False,
                "default": "orb"
            },
            "device": {
                "type": "str",
                "required": False,
                "default": "cuda"
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Contains results_df, total_calculated, output_file"
        }
    },
    
    "tool_train_ml_model": {
        "name": "tool_train_ml_model",
        "description": "Train ML model (equivariant NN or XGBoost) to predict material properties",
        "category": "Machine Learning",
        "inputs": {
            "data_file": {
                "type": "str",
                "required": True,
                "description": "Training data CSV path, must contain feature and target columns"
            },
            "scalar_columns": {
                "type": "List[str]",
                "required": True,
                "description": "Feature column name list, e.g. ['ICOHP', 'Ma-OOH', 'EIMa', ...]"
            },
            "target_column": {
                "type": "str",
                "required": True,
                "description": "Target property column name, e.g. 'AEM' or 'OPM'"
            },
            "save_path": {
                "type": "str",
                "required": False,
                "default": "trained_model.pkl",
                "description": "Model save path"
            },
            "train_ratio": {
                "type": "float",
                "required": False,
                "default": 0.8,
                "description": "Training split ratio，0-1between"
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Contains train_mae, train_rmse, train_r2, val_mae, val_rmse, val_r2, model_path"
        },
        "example": {
            "input": {
                "data_file": "aem.csv",
                "scalar_columns": ["ICOHP", "Ma-OOH", "EIMa"],
                "target_column": "AEM",
                "save_path": "model.pkl"
            },
            "output": {
                "val_mae": 0.123,
                "val_rmse": 0.156,
                "val_r2": 0.89,
                "model_path": "model.pkl"
            }
        }
    },
    
    "tool_predict_properties": {
        "name": "tool_predict_properties",
        "description": "Predict properties of new materials using a trained model",
        "category": "Machine Learning",
        "inputs": {
            "model_path": {
                "type": "str",
                "required": True,
                "description": "Path to trained model file"
            },
            "data_file": {
                "type": "str",
                "required": True,
                "description": "Data CSV file for prediction，Must contain the same feature columns as training"
            },
            "scalar_columns": {
                "type": "List[str]",
                "required": True,
                "description": "List of feature column names，Must match those used in training"
            },
            "output_file": {
                "type": "str",
                "required": False,
                "default": "predictions.csv",
                "description": "Prediction output file path"
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Containstotal_predicted, output_file, predicted_mean, predicted_std, predicted_min, predicted_max"
        }
    },
    
    "tool_rank_materials": {
        "name": "tool_rank_materials",
        "description": "Rank materials by specified property and return top N candidates",
        "category": "Result Analysis",
        "inputs": {
            "data_file": {
                "type": "str",
                "required": True,
                "description": "Data CSV file path"
            },
            "property_column": {
                "type": "str",
                "required": True,
                "description": "Property column name to sort by"
            },
            "ascending": {
                "type": "bool",
                "required": False,
                "default": True,
                "description": "Trueisascending (smallest to largest)，Falseisdescending (largest to smallest)"
            },
            "top_n": {
                "type": "int",
                "required": False,
                "default": 20,
                "description": "Return top Nmaterials"
            },
            "output_file": {
                "type": "str",
                "required": False,
                "default": None,
                "description": "Output file path"
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Containstop_materials（top N materials list）、total_screened、top_n、output_file"
        }
    },
    
    "tool_filter_candidates": {
        "name": "tool_filter_candidates",
        "description": "Filter best candidate materials by multiple quantitative criteria",
        "category": "Result Analysis",
        "inputs": {
            "data_file": {
                "type": "str",
                "required": True,
                "description": "Data CSV file path"
            },
            "criteria": {
                "type": "Dict[str, Tuple[str, float]]",
                "required": True,
                "description": "Filter criteria dictionary，Format:{column name: (operator, threshold)}，Operators can be'<', '>', '<=', '>=', '=='"
            },
            "top_n": {
                "type": "int",
                "required": False,
                "default": 20
            },
            "output_file": {
                "type": "str",
                "required": False,
                "default": None
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Containsfiltered_materials、total_input、total_filtered、criteria、output_file"
        },
        "example": {
            "input": {
                "data_file": "predictions.csv",
                "criteria": {
                    "predicted_property": ("<", 0.5),
                    "stability": (">", 0.0)
                },
                "top_n": 10
            },
            "output": {
                "total_input": 1650,
                "total_filtered": 10,
                "filtered_materials": [...]
            }
        }
    },
    
    "tool_analyze_distribution": {
        "name": "tool_analyze_distribution",
        "description": "Analyze statistical distribution of data column（mean, std, quantiles, etc.）",
        "category": "Result Analysis",
        "inputs": {
            "data_file": {
                "type": "str",
                "required": True,
                "description": "Data CSV file path"
            },
            "column": {
                "type": "str",
                "required": True,
                "description": "Column name to analyze"
            }
        },
        "outputs": {
            "type": "Dict[str, float]",
            "description": "Containscount, mean, std, min, max, median, q25, q75Statistics"
        }
    },
    
    "tool_generate_summary_report": {
        "name": "tool_generate_summary_report",
        "description": "Generate complete summary statistics report for multiple data columns",
        "category": "Result Analysis",
        "inputs": {
            "data_file": {
                "type": "str",
                "required": True,
                "description": "Data CSV file path"
            },
            "analysis_columns": {
                "type": "List[str]",
                "required": True,
                "description": "List of column names to analyze"
            },
            "output_file": {
                "type": "str",
                "required": False,
                "default": None,
                "description": "Report output JSON file path"
            }
        },
        "outputs": {
            "type": "Dict[str, Any]",
            "description": "Containstotal_materials、columns_analyzed、statistics（Detailed statistics per column）"
        }
    }
}


def get_tool_list() -> List[str]:
    """Get list of all available tool names"""
    return list(TOOL_DEFINITIONS.keys())


def get_tool_info(tool_name: str) -> Dict[str, Any]:
    """Get detailed info for a specific tool"""
    return TOOL_DEFINITIONS.get(tool_name, {})


def get_tools_by_category(category: str) -> List[str]:
    """Get tool list by category"""
    return [
        name for name, info in TOOL_DEFINITIONS.items()
        if info.get('category') == category
    ]


# Example usage
if __name__ == "__main__":
    print("=" * 80)
    print("ToolModule loadedSuccess")
    print("=" * 80)
    
    print("\nAvailable tool classes:")
    print("1. DFTCalculator - DFT Calculation")
    print("2. EquivariantNNTrainer - Equivariant NN training")
    print("3. PropertyPredictor - Property prediction")
    print("4. ResultAnalyzer - Result Analysis")
    
    print("\nCallable tool functions:")
    for i, tool_name in enumerate(get_tool_list(), 1):
        tool_info = get_tool_info(tool_name)
        print(f"{i}. {tool_name}")
        print(f"   Category: {tool_info.get('category')}")
        print(f"   Description: {tool_info.get('description')}")
    
    print("\nBy categoryGrouped:")
    for category in ["DFT Calculation", "Machine Learning", "Result Analysis"]:
        tools = get_tools_by_category(category)
        print(f"\n{category} ({len(tools)}item(s)Tool):")
        for tool in tools:
            print(f"  - {tool}")
