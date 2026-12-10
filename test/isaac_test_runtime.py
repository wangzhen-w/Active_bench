"""Small headless Isaac bootstrap shared by GPU integration checks."""

import atexit
import json
import os
import sys
from pathlib import Path
import tempfile


def start(gpu=0):
    work = Path(tempfile.mkdtemp(prefix='active-bench-curobo-isaac-'))
    (work / 'runtime').mkdir(mode=0o700)
    icd = work / 'nvidia_icd.json'
    icd.write_text(json.dumps({'file_format_version': '1.0.0', 'ICD': {
        'library_path': '/usr/lib/x86_64-linux-gnu/libGLX_nvidia.so.0', 'api_version': '1.3.0'}}))
    os.environ.update(XDG_RUNTIME_DIR=str(work / 'runtime'), OMNI_KIT_ACCEPT_EULA='YES',
                      VK_ICD_FILENAMES=str(icd), VK_DRIVER_FILES=str(icd),
                      CUDA_VISIBLE_DEVICES=str(gpu), OMP_NUM_THREADS='4',
                      OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    from env.simulation_manager import create_application
    app = create_application({'headless': True, 'device': 'cuda:0', 'fast_shutdown': True,
                             'multi_gpu': False, 'width': 64, 'height': 64,
                             'kit_args': ' '.join([
                                 f'--/renderer/activeGpu={gpu}', '--/physics/cudaDevice=0',
                                 '--/plugins/carb.tasking.plugin/threadCount=4',
                                 '--/plugins/omni.tbb.globalcontrol/maxThreadCount=4',
                                 '--/crashreporter/enabled=false', f'--/log/file={work}/kit.log'])})
    exit_code = 0
    previous_hook = sys.excepthook
    def report_exception(*args):
        nonlocal exit_code
        exit_code = 1
        previous_hook(*args)
    sys.excepthook = report_exception
    def close():
        app._app.post_quit(exit_code)
        app.close()
    atexit.register(close)
    return app
