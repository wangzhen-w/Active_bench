# Test files

Keep test-only files, including camera profiles, fixtures, and verification scripts, under `test/`.

Retain robot URDF and mesh source files used to rebuild or edit runtime models.

# code_gen

Keep `code_gen/` empty. Store configured robot assets under `assets/robot/<model>/`; do not leave temporary robot update scripts in the project.

# Render outputs

Put only the images or videos requested by the user in result directories. Keep temporary scenes and logs in temporary directories, and export diagnostic reports only when requested.
