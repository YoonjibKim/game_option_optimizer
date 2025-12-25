import clr
import os

class SystemProfiler:
    def __init__(self, dll_path="Utilities/LibreHardwareMonitorLib.dll"):
        dll_path = os.path.abspath(dll_path)
        if not os.path.exists(dll_path):
            raise FileNotFoundError(f"LibreHardwareMonitorLib.dll not found at {dll_path}")

        clr.AddReference(dll_path) # noqa

        from LibreHardwareMonitor import Hardware # noqa

        self.Hardware = Hardware
        self.computer = self.Hardware.Computer()
        self.computer.IsCpuEnabled = True
        self.computer.IsGpuEnabled = True
        self.computer.IsMemoryEnabled = True
        self.computer.IsMotherboardEnabled = True
        self.computer.IsStorageEnabled = True
        self.computer.IsNetworkEnabled = True
        self.computer.Open()

    def __collect_by_type(self, hw_type):
        results = {}
        for hw in self.computer.Hardware:
            if str(hw.HardwareType) == str(hw_type):
                hw.Update()
                for sensor in hw.Sensors:
                    if sensor.Value is None:
                        continue
                    results[sensor.Name] = {
                        "Value": sensor.Value,
                        "Min": sensor.Min,
                        "Max": sensor.Max,
                        "Type": str(sensor.SensorType)
                    }
        return results

    def get_cpu_status(self):
        return self.__collect_by_type(self.Hardware.HardwareType.Cpu)

    def get_gpu_status(self):
        gpu_data = {}
        gpu_data.update(self.__collect_by_type(self.Hardware.HardwareType.GpuNvidia))
        gpu_data.update(self.__collect_by_type(self.Hardware.HardwareType.GpuAmd))
        gpu_data.update(self.__collect_by_type(self.Hardware.HardwareType.GpuIntel))
        return gpu_data

    def get_memory_status(self):
        return self.__collect_by_type(self.Hardware.HardwareType.Memory)

    def get_storage_status(self):
        return self.__collect_by_type(self.Hardware.HardwareType.Storage)

    def get_network_status(self):
        return self.__collect_by_type(self.Hardware.HardwareType.Network)
