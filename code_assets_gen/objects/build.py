"""Rebuild the active benchmark objects without launching Kit."""

from . import (
    balance_scale,
    bodywork,
    card_house,
    claw_machine,
    clevis,
    copy_desk,
    cycle_repair,
    dual_monitor,
    inspection,
    label_printer,
    leveling_wedge,
    mini_pc,
    monitor,
    monitor_riser,
    picture,
    plush,
    recover_remote,
    small_repairs,
    spare_battery,
    usb_drive,
    wired_desktop,
)


def build():
    for source in (
        balance_scale,
        bodywork,
        card_house,
        plush,
        claw_machine,
        clevis,
        copy_desk,
        cycle_repair,
        dual_monitor,
        inspection,
        label_printer,
        leveling_wedge,
        mini_pc,
        monitor,
        monitor_riser,
        picture,
        recover_remote,
        small_repairs,
        spare_battery,
        usb_drive,
        wired_desktop,
    ):
        source.build()


if __name__ == "__main__":
    build()
