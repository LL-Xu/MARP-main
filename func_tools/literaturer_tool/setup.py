#!/usr/bin/env python3
"""
Setup configuration for crawler package
"""
from setuptools import setup, find_packages
from pathlib import Path

# Read README
readme_path = Path(__file__).parent / "README.md"
long_description = readme_path.read_text(encoding='utf-8') if readme_path.exists() else ""

# Read requirements
requirements_path = Path(__file__).parent / "requirements.txt"
requirements = []
if requirements_path.exists():
    with open(requirements_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and not line.startswith('['):
                requirements.append(line)

setup(
    name="crawler",
    version="2.1.0",
    author="Academic Research Team",
    author_email="research@example.com",
    description="Academic Literature Crawler and Structured Data Mining System",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/example/crawler",
    packages=find_packages(exclude=['tests', 'tests.*', '*.egg-info']),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Science/Research",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Scientific/Engineering",
        "Topic :: Text Processing :: Markup",
    ],
    python_requires=">=3.9",
    install_requires=requirements,
    extras_require={
        'dev': [
            'pytest>=7.4.0',
            'pytest-cov>=4.1.0',
            'pytest-mock>=3.11.0',
            'black>=23.0.0',
            'flake8>=6.0.0',
            'mypy>=1.5.0',
            'pylint>=2.17.0',
        ],
    },
    entry_points={
        'console_scripts': [
            'crawler=crawler.main:main',
        ],
    },
    include_package_data=True,
    package_data={
        'crawler': [
            '*.yaml',
            '*.json',
        ],
    },
    zip_safe=False,
)
