import os
import sys
import platform

# introduce packages
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vendor"))

def log(msg):
    print(f"[{__package__}]: {msg}")

from .anisotropic_kuwahara import *

log(f"{sys.version=}")
log(f"{platform.machine()=}")

Krita.instance().addExtension(AnisotropicKuwahara(Krita.instance()))
