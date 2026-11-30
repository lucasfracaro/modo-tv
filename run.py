#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inicia o Modo TV direto da pasta do projeto: python3 run.py [opções]."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modotv.__main__ import main  # noqa: E402

main()
