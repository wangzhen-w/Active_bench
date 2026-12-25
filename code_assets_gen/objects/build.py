"""Rebuild the active benchmark objects without launching Kit."""

from . import (
    acrylic, balance_scale, basil, card_house, cd_browser, child_hanger, clevis, copy_desk, dishwasher,
    dispatch, device_stand, domino, dosing_gauge, dual_monitor, gallery, inspection, label_printer, leveling_wedge,
    mini_pc, monitor, monitor_riser, picture, plant_dolly, recover_remote,
    set_audio_mix, set_timer_dial, spare_battery, tea_drawer, twin_supply, usb_drive,
)


def build():
    for source in (
        acrylic, balance_scale, basil, card_house, cd_browser, child_hanger, clevis, copy_desk, dishwasher,
        dispatch, device_stand, domino, dosing_gauge, dual_monitor, gallery, inspection, label_printer, leveling_wedge,
        mini_pc, monitor, monitor_riser, picture, plant_dolly, recover_remote,
        set_audio_mix, set_timer_dial, spare_battery, tea_drawer, twin_supply, usb_drive,
    ):
        source.build()


if __name__ == "__main__":
    build()
