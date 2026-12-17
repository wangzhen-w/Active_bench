"""Rebuild the active benchmark objects without launching Kit."""

from . import (
    balance_scale, breakfast, card_house, clevis, dispatch, domino, dosing_gauge, gallery, inspection,
    label_printer, mini_pc, monitor, rack_clean_plate, recover_remote, reset_service_panel,
    set_audio_mix, set_timer_dial, spare_battery, spice_wheel, tea_drawer, twin_supply, usb_drive,
)


def build():
    for source in (
        balance_scale, breakfast, card_house, clevis, dispatch, domino, dosing_gauge, gallery, inspection,
        label_printer, mini_pc, monitor, rack_clean_plate, recover_remote, reset_service_panel,
        set_audio_mix, set_timer_dial, spare_battery, spice_wheel, tea_drawer, twin_supply, usb_drive,
    ):
        source.build()


if __name__ == "__main__":
    build()
