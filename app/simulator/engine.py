"""Petrol engine: gear choice, RPM, load, fuel and coolant temperature.

Fuel follows a Willans line: the fuel burnt pays for the work at the wheels plus
the engine's own friction, so idling costs fuel and load, RPM and L/h agree.
"""
from dataclasses import dataclass

IDLE_RPM = 750
MAX_RPM = 6000
UPSHIFT_FLOOR_RPM = 1250
GEAR_RPM_PER_KMH = (118.0, 66.0, 44.0, 33.0, 26.5)

DISPLACEMENT_M3 = 1.6e-3
FRICTION_PRESSURE_PA = 1.6e5
MAX_TORQUE_NM = 150.0
MAX_POWER_W = 85_000.0
AUXILIARY_POWER_W = 800.0
INDICATED_EFFICIENCY = 0.36
PETROL_J_PER_LITRE = 32.2e6
RAD_PER_S_PER_RPM = 0.10472

# Air still flows through a closed throttle, so the ECU never reports 0 while running
MIN_RUNNING_LOAD = 10.0

HEAT_CAPACITY_J_PER_K = 70_000.0
COOLANT_HEAT_SHARE = 0.30
BLOCK_LOSS_W_PER_K = 12.0
RADIATOR_W_PER_K = 1_500.0
THERMOSTAT_OPENS_C = 88.0
THERMOSTAT_RANGE_C = 10.0


@dataclass(slots=True)
class Engine:
    ambient_c: float
    coolant_c: float
    running: bool = False
    rpm: float = 0.0
    load_pct: float = 0.0
    fuel_lph: float = 0.0

    def stop(self) -> None:
        self.running = False
        self.rpm = self.load_pct = self.fuel_lph = 0.0

    def step(self, speed_kmh: float, traction_w: float, dt: float) -> None:
        """Advance ``dt`` seconds delivering ``traction_w`` at the gearbox output."""
        if self.running:
            self._burn(speed_kmh, traction_w)
        self._exchange_heat(dt)

    def _burn(self, speed_kmh: float, traction_w: float) -> None:
        brake_w = max(0.0, traction_w) + AUXILIARY_POWER_W
        self.rpm = self._pick_rpm(speed_kmh, brake_w)

        # Engine braking: the injectors close until the revs approach idle
        if traction_w < 0 and self.rpm > UPSHIFT_FLOOR_RPM:
            self.load_pct = MIN_RUNNING_LOAD
            self.fuel_lph = 0.0
            return

        cold = 1.0 + 0.6 * max(0.0, 90.0 - self.coolant_c) / 70.0
        friction_nm = cold * FRICTION_PRESSURE_PA * DISPLACEMENT_M3 / 12.566
        omega = self.rpm * RAD_PER_S_PER_RPM
        indicated_nm = min(brake_w / omega, MAX_TORQUE_NM) + friction_nm
        self.load_pct = max(MIN_RUNNING_LOAD, 100.0 * indicated_nm / (MAX_TORQUE_NM + friction_nm))
        self.fuel_lph = indicated_nm * omega / INDICATED_EFFICIENCY / PETROL_J_PER_LITRE * 3600.0

    def _pick_rpm(self, speed_kmh: float, brake_w: float) -> float:
        """Highest gear that still pulls: how a driver or an automatic saves fuel."""
        idle = IDLE_RPM + 4.0 * max(0.0, 70.0 - self.coolant_c)
        chosen = max(idle, min(MAX_RPM, GEAR_RPM_PER_KMH[0] * speed_kmh))
        for ratio in GEAR_RPM_PER_KMH:
            rpm = ratio * speed_kmh
            if rpm < UPSHIFT_FLOOR_RPM:
                break
            if rpm <= MAX_RPM and brake_w <= available_power_w(rpm):
                chosen = rpm
        return chosen

    def _exchange_heat(self, dt: float) -> None:
        above_ambient = self.coolant_c - self.ambient_c
        heat_in = self.fuel_lph / 3600.0 * PETROL_J_PER_LITRE * COOLANT_HEAT_SHARE
        loss = BLOCK_LOSS_W_PER_K
        if self.running:
            opening = (self.coolant_c - THERMOSTAT_OPENS_C) / THERMOSTAT_RANGE_C
            loss += RADIATOR_W_PER_K * min(1.0, max(0.0, opening))
        self.coolant_c += (heat_in - loss * above_ambient) * dt / HEAT_CAPACITY_J_PER_K


def available_power_w(rpm: float) -> float:
    return min(MAX_TORQUE_NM * rpm * RAD_PER_S_PER_RPM, MAX_POWER_W)
