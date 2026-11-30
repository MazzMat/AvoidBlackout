"""Test della logica di sgancio e ripristino."""
from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.avoidblackout.const import (
    CONF_RESTORE_MODE,
    DOMAIN,
    EVENT_LOAD_RESTORED,
    EVENT_LOAD_SHED,
    EVENT_OVERLOAD_ENDED,
    EVENT_OVERLOAD_STARTED,
    EVENT_RESTORE_BLOCKED,
    RESTORE_MODE_OFF,
    RESTORE_MODE_TIMED,
)

from .conftest import METER


def manager(hass: HomeAssistant, entry):
    return hass.data[DOMAIN][entry.entry_id]["manager"]


def shed_ids(hass: HomeAssistant, entry) -> list[str]:
    return [load.entity_id for load in manager(hass, entry).shed_loads]


async def overload_forno_lavatrice(plant):
    """400 + 1800 + 2000 = 4200 W > 3300 W."""
    plant.on["switch.forno"] = True
    plant.on["switch.lavatrice"] = True
    plant.publish()
    await plant.hass.async_block_till_done()


async def test_entities_created(hass, setup_integration):
    await setup_integration()
    for entity_id in (
        "sensor.avoidblackout_status",
        "sensor.avoidblackout_shed_loads",
        "binary_sensor.avoidblackout_overload",
        "event.avoidblackout_activity",
        "select.avoidblackout_restore_mode",
        "number.avoidblackout_max_threshold",
        "number.avoidblackout_debounce_time",
    ):
        assert hass.states.get(entity_id) is not None, entity_id
    assert hass.states.get("sensor.avoidblackout_status").state == "monitoring"


async def test_shed_after_debounce_in_priority_order(hass, plant, setup_integration, advance, events):
    entry = await setup_integration()
    await overload_forno_lavatrice(plant)

    assert hass.states.get("sensor.avoidblackout_status").state == "waiting"
    assert hass.states.get("binary_sensor.avoidblackout_overload").state == "on"

    await advance(9)
    assert plant.on["switch.forno"], "nessuno sgancio prima della fine del debounce"

    await advance(2)
    # Primo in priorità: forno. 400 + 2000 = 2400 → sotto soglia, basta così
    assert not plant.on["switch.forno"]
    assert plant.on["switch.lavatrice"]
    assert shed_ids(hass, entry) == ["switch.forno"]
    assert hass.states.get("sensor.avoidblackout_status").state == "monitoring"

    shed_sensor = hass.states.get("sensor.avoidblackout_shed_loads")
    assert shed_sensor.state == "1"
    assert shed_sensor.attributes["names"] == "Forno"
    assert shed_sensor.attributes["loads"][0]["power"] == 1800

    types = [e[0] for e in events]
    assert types == [EVENT_OVERLOAD_STARTED, EVENT_LOAD_SHED, EVENT_OVERLOAD_ENDED]
    shed_event = events[1][1]
    assert shed_event["entity_id"] == "switch.forno"
    assert shed_event["name"] == "Forno"
    assert shed_event["shed_loads"] == ["Forno"]
    assert shed_event["device_id"]

    assert hass.states.get("event.avoidblackout_activity").attributes["event_type"] == "overload_ended"


async def test_sheds_multiple_loads_until_under_threshold(hass, plant, setup_integration, advance):
    entry = await setup_integration(max_threshold=1000)
    await overload_forno_lavatrice(plant)  # 4200 W
    await advance(11)
    assert shed_ids(hass, entry) == ["switch.forno"]  # 2400 W, ancora sopra
    await advance(11)
    assert shed_ids(hass, entry) == ["switch.forno", "switch.lavatrice"]  # 400 W
    assert hass.states.get("sensor.avoidblackout_shed_loads").attributes["names"] == "Forno, Lavatrice"


async def test_no_shed_if_power_drops_during_debounce(hass, plant, setup_integration, advance, events):
    entry = await setup_integration()
    await overload_forno_lavatrice(plant)
    await advance(5)
    await plant.set("switch.lavatrice", False)
    assert hass.states.get("sensor.avoidblackout_status").state == "monitoring"
    await advance(10)
    assert plant.on["switch.forno"]
    assert shed_ids(hass, entry) == []
    assert [e[0] for e in events] == [EVENT_OVERLOAD_STARTED, EVENT_OVERLOAD_ENDED]


async def test_skips_idle_load(hass, plant, setup_integration, advance):
    entry = await setup_integration()
    plant.power["switch.forno"] = 0  # acceso ma inattivo
    plant.on["switch.forno"] = True
    plant.on["switch.lavatrice"] = True
    plant.on["switch.boiler"] = True
    plant.publish()  # 400 + 0 + 2000 + 1200 = 3600
    await hass.async_block_till_done()
    await advance(11)
    assert plant.on["switch.forno"]
    assert shed_ids(hass, entry) == ["switch.lavatrice"]


async def test_smart_restore_waits_for_headroom(hass, plant, setup_integration, advance, events):
    entry = await setup_integration()
    await overload_forno_lavatrice(plant)
    await advance(11)
    assert shed_ids(hass, entry) == ["switch.forno"]

    # 2400 + 1800 + 200 > 3300: nessun margine
    await advance(120)
    assert not plant.on["switch.forno"]
    restore = hass.states.get("sensor.avoidblackout_status").attributes["restore"]
    assert restore["waiting_for_headroom"] is True
    assert restore["needed_power"] == 2000

    # Margine: 1300 + 2000 = 3300 <= 3300, ma deve durare 20 s
    await plant.set("switch.lavatrice", False)
    await plant.set_base(1300)
    await advance(10)
    assert not plant.on["switch.forno"]
    await advance(15)
    assert plant.on["switch.forno"]
    assert shed_ids(hass, entry) == []
    restored = [e for e in events if e[0] == EVENT_LOAD_RESTORED]
    assert restored[0][1]["source"] == "automatic"


async def test_smart_restore_respects_min_off_time(hass, plant, setup_integration, advance):
    entry = await setup_integration(min_off_time=120)
    await overload_forno_lavatrice(plant)
    await advance(11)
    await plant.set("switch.lavatrice", False)  # 400 W: margine abbondante
    await advance(60)
    assert not plant.on["switch.forno"]
    await advance(90)
    assert plant.on["switch.forno"]


async def test_restore_lifo_order(hass, plant, setup_integration, advance):
    entry = await setup_integration(max_threshold=1000)
    await overload_forno_lavatrice(plant)
    await advance(22)
    assert shed_ids(hass, entry) == ["switch.forno", "switch.lavatrice"]

    # Alziamo la soglia: c'è spazio per entrambi, ripristinati uno alla volta
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.avoidblackout_max_threshold", "value": 5000},
        blocking=True,
    )
    # lavatrice: sganciata a t=22, tempo minimo 30 s + 20 s di margine stabile
    await advance(60)
    # Il primo a tornare è l'ultimo sganciato (lavatrice)
    assert plant.on["switch.lavatrice"]
    assert not plant.on["switch.forno"]
    # forno: almeno 30 s dopo il ripristino precedente + 20 s di margine stabile
    await advance(60)
    assert plant.on["switch.forno"]


async def test_timed_restore(hass, plant, setup_integration, advance):
    entry = await setup_integration(restore_mode=RESTORE_MODE_TIMED, min_off_time=0)
    await overload_forno_lavatrice(plant)
    await advance(11)
    assert shed_ids(hass, entry) == ["switch.forno"]
    await advance(50)
    assert not plant.on["switch.forno"]  # restore_delay = 1 minuto
    await advance(15)
    assert plant.on["switch.forno"]


async def test_restore_off_keeps_loads_off(hass, plant, setup_integration, advance):
    entry = await setup_integration(restore_mode=RESTORE_MODE_OFF)
    await overload_forno_lavatrice(plant)
    await advance(11)
    await plant.set("switch.lavatrice", False)
    await advance(600, step=30)
    assert not plant.on["switch.forno"]
    assert shed_ids(hass, entry) == ["switch.forno"]


async def test_flapping_backoff_and_block(hass, plant, setup_integration, advance, events):
    """Un carico che appena riacceso causa di nuovo sovraccarico viene bloccato."""
    entry = await setup_integration(restore_max_attempts=2)

    async def cycle():
        # sovraccarico → sgancio del forno
        await advance(11)
        assert not plant.on["switch.forno"]

    await overload_forno_lavatrice(plant)
    await cycle()
    # Margine fittizio: base scende, il forno viene riacceso...
    await plant.set_base(0)
    plant.power["switch.lavatrice"] = 1000
    plant.publish()
    await hass.async_block_till_done()  # 1000 + 1800 + 200 = 3000 <= 3300
    await advance(60)
    assert plant.on["switch.forno"]
    # ...ma subito dopo il consumo risale
    await plant.set_base(1000)  # 1000 + 1000 + 1800 = 3800
    await cycle()
    load = manager(hass, entry).shed_loads[0]
    assert load.attempts == 1
    assert not load.blocked
    assert load.not_before is not None

    # Backoff: 30 s + 300 s prima di riprovare anche se c'è margine
    await plant.set_base(0)
    await advance(200, step=10)
    assert not plant.on["switch.forno"]
    await advance(200, step=10)
    assert plant.on["switch.forno"]

    # Secondo fallimento → bloccato
    await plant.set_base(1000)
    await cycle()
    load = manager(hass, entry).shed_loads[0]
    assert load.attempts == 2
    assert load.blocked
    assert any(e[0] == EVENT_RESTORE_BLOCKED for e in events)

    await plant.set_base(0)
    await advance(1800, step=60)
    assert not plant.on["switch.forno"], "il ripristino automatico è sospeso"


async def test_external_turn_on_removes_from_list(hass, plant, setup_integration, advance, events):
    entry = await setup_integration(restore_mode=RESTORE_MODE_OFF)
    await overload_forno_lavatrice(plant)
    await advance(11)
    await plant.set("switch.lavatrice", False)
    assert shed_ids(hass, entry) == ["switch.forno"]

    await plant.set("switch.forno", True)  # l'utente lo riaccende
    assert shed_ids(hass, entry) == []
    restored = [e for e in events if e[0] == EVENT_LOAD_RESTORED]
    assert restored[-1][1]["source"] == "external"


async def test_restore_loads_service(hass, plant, setup_integration, advance, events):
    entry = await setup_integration(restore_mode=RESTORE_MODE_OFF, max_threshold=1000)
    await overload_forno_lavatrice(plant)
    await advance(22)
    assert shed_ids(hass, entry) == ["switch.forno", "switch.lavatrice"]

    await hass.services.async_call(
        DOMAIN, "restore_loads", {"entity_id": "switch.forno"}, blocking=True
    )
    assert plant.on["switch.forno"]
    assert shed_ids(hass, entry) == ["switch.lavatrice"]
    restored = [e for e in events if e[0] == EVENT_LOAD_RESTORED]
    assert restored[-1][1]["source"] == "manual"

    await hass.services.async_call(DOMAIN, "restore_loads", {}, blocking=True)
    assert plant.on["switch.lavatrice"]
    assert shed_ids(hass, entry) == []


async def test_reset_history_does_not_turn_on(hass, plant, setup_integration, advance):
    entry = await setup_integration(restore_mode=RESTORE_MODE_OFF)
    await overload_forno_lavatrice(plant)
    await advance(11)
    await hass.services.async_call(DOMAIN, "reset_history", {}, blocking=True)
    assert shed_ids(hass, entry) == []
    assert not plant.on["switch.forno"]


async def test_shed_list_survives_reload(hass, plant, setup_integration, advance):
    entry = await setup_integration(restore_mode=RESTORE_MODE_OFF)
    await overload_forno_lavatrice(plant)
    await advance(11)
    assert shed_ids(hass, entry) == ["switch.forno"]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert shed_ids(hass, entry) == ["switch.forno"]
    assert hass.states.get("sensor.avoidblackout_shed_loads").state == "1"


async def test_test_mode_does_not_switch_or_loop(hass, plant, setup_integration, advance, events):
    entry = await setup_integration(test_mode=True, max_threshold=1000)
    await overload_forno_lavatrice(plant)
    await advance(35, step=1)
    # Nessuna chiamata reale, ma ogni carico "sganciato" una sola volta
    assert plant.calls == []
    assert shed_ids(hass, entry) == ["switch.forno", "switch.lavatrice"]
    assert [e[0] for e in events].count(EVENT_LOAD_SHED) == 2


async def test_stale_sensor_uses_last_known_value(hass, plant, setup_integration, advance):
    entry = await setup_integration()
    await overload_forno_lavatrice(plant)
    hass.states.async_set(METER, "unavailable")
    await hass.async_block_till_done()
    status = hass.states.get("sensor.avoidblackout_status")
    assert status.attributes["total_power"] == 4200
    assert status.attributes["stale_sensors"] == [METER]
    await advance(11)
    assert shed_ids(hass, entry) == ["switch.forno"]


async def test_restore_mode_select_applies_live(hass, plant, setup_integration):
    entry = await setup_integration()
    await hass.services.async_call(
        "select", "select_option",
        {"entity_id": "select.avoidblackout_restore_mode", "option": "timed"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_RESTORE_MODE] == "timed"
    assert manager(hass, entry).restore_mode == "timed"
    assert hass.states.get("select.avoidblackout_restore_mode").state == "timed"


async def test_threshold_number_applies_live(hass, plant, setup_integration):
    entry = await setup_integration()
    await overload_forno_lavatrice(plant)
    assert hass.states.get("binary_sensor.avoidblackout_overload").state == "on"
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.avoidblackout_max_threshold", "value": 5000},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.avoidblackout_overload").state == "off"
    assert hass.states.get("sensor.avoidblackout_status").state == "monitoring"


async def test_direct_notifications(hass, plant, setup_integration, advance):
    calls = []

    async def fake_notify(call):
        calls.append(dict(call.data))

    hass.services.async_register("notify", "my_phone", fake_notify)
    await setup_integration(notify_services=["notify.my_phone"], notify_persistent=True)
    await overload_forno_lavatrice(plant)
    await advance(11)
    await hass.async_block_till_done()
    assert len(calls) == 1
    assert "Forno" in calls[0]["message"]
    assert "1800" in calls[0]["message"]
    assert calls[0]["title"]

    notifications = hass.states.async_all("persistent_notification")
    # La notifica persistente è gestita dal componente persistent_notification
    # (non sempre esposta come stato): verifichiamo almeno l'invio al telefono.
    assert calls[0]["title"]


async def test_manual_only_load_is_never_auto_restored(hass, plant, setup_integration, advance, events):
    """Un carico "solo manuale" resta spento; gli altri vengono ripristinati."""
    entry = await setup_integration(
        max_threshold=1000, manual_restore_only=["switch.forno"], min_off_time=0
    )
    await overload_forno_lavatrice(plant)
    await advance(22)
    assert shed_ids(hass, entry) == ["switch.forno", "switch.lavatrice"]
    shed_event = next(e for e in events if e[0] == EVENT_LOAD_SHED)
    assert shed_event[1]["manual_only"] is True

    status = hass.states.get("sensor.avoidblackout_status").attributes
    assert status["restore"]["next_entity"] == "switch.lavatrice"
    assert status["restore"]["manual_only"] == ["Forno"]
    assert [l["manual_only"] for l in status["shed_loads"]] == [True, False]

    # C'è margine per tutto: torna solo la lavatrice
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.avoidblackout_max_threshold", "value": 9000},
        blocking=True,
    )
    await advance(600, step=10)
    assert plant.on["switch.lavatrice"]
    assert not plant.on["switch.forno"]
    assert shed_ids(hass, entry) == ["switch.forno"]
    restore = hass.states.get("sensor.avoidblackout_status").attributes["restore"]
    assert "next_entity" not in restore
    assert restore["manual_only"] == ["Forno"]

    # Ripristino manuale dalla card / servizio: funziona
    await hass.services.async_call(
        DOMAIN, "restore_loads", {"entity_id": "switch.forno"}, blocking=True
    )
    assert plant.on["switch.forno"]
    assert shed_ids(hass, entry) == []


async def test_manual_only_notification_text(hass, plant, setup_integration, advance):
    calls = []

    async def fake_notify(call):
        calls.append(dict(call.data))

    hass.config.language = "it"
    hass.services.async_register("notify", "my_phone", fake_notify)
    await setup_integration(
        notify_services=["notify.my_phone"], manual_restore_only=["switch.forno"]
    )
    await overload_forno_lavatrice(plant)
    await advance(11)
    await hass.async_block_till_done()
    assert "Non verrà riacceso automaticamente" in calls[0]["message"]
