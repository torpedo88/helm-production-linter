from setuptools import setup, find_packages

setup(
    name="helm-production-linter",
    version="0.1.0",
    description="Validate Helm charts against production readiness standards",
    author="Maharjaa",
    packages=find_packages(exclude=["tests*"]),
    python_requires=">=3.10",
    install_requires=[
        "click>=8.0",
        "pyyaml>=6.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0",
            "pytest-cov>=4.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "helm-lint=helm_linter.cli:main",
        ],
    },
    include_package_data=True,
    package_data={"": ["rules/*.yaml"]},
)
