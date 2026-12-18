"""Rebuild the active benchmark objects without launching Kit."""

from . import (
    balance_scale, breakfast, card_house, clevis, coffee, commuter_pack, copy_desk, dishwasher,
    dispatch, domino, dosing_gauge, dual_monitor, gallery, inspection, label_printer, leveling_wedge,
    mini_pc, monitor, monitor_riser, picture, rack_clean_plate, recover_remote, reset_service_panel,
    set_audio_mix, set_timer_dial, spare_battery, tea_drawer, twin_supply, usb_drive,
)


def build():
    for source in (
        balance_scale, breakfast, card_house, clevis, coffee, commuter_pack, copy_desk, dishwasher,
        dispatch, domino, dosing_gauge, dual_monitor, gallery, inspection, label_printer, leveling_wedge,
        mini_pc, monitor, monitor_riser, picture, rack_clean_plate, recover_remote, reset_service_panel,
        set_audio_mix, set_timer_dial, spare_battery, tea_drawer, twin_supply, usb_drive,
    ):
        source.build()


if __name__ == "__main__":
    build()
