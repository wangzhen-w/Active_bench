"""Rebuild every benchmark object from its parameterised source, without launching Kit."""

from . import (air_filter, balance_scale, card_house, clevis, coasters, dispatch, domino, dosing_gauge, inspection, level_platform,
               marble_run, mini_pc, mug_rack, reset_service_panel, set_audio_mix, set_length_stop, set_timer_dial,
               socket_case, spare_battery, tea_drawer, usb_drive)


def build():
    for source in (mini_pc, usb_drive, domino, dispatch, balance_scale, set_length_stop, set_timer_dial,
                   reset_service_panel, marble_run, socket_case, air_filter, clevis, coasters,
                   dosing_gauge, level_platform, mug_rack, tea_drawer, set_audio_mix, spare_battery, inspection,
                   card_house):
        source.build()


if __name__ == "__main__":
    build()
