import binascii
import logging
import base64
from typing import Generic, TypeVar, Union, Optional
from core.datatypes.monitoring_data import MonitoringData
from core.datatypes.status_data import StatusData
from core.datatypes.firmware_info import FirmwareInfo
from core.datatypes.channel_settings import ChannelSettings
from core.datatypes.remote_control_data import RemoteControlData
from core.datatypes.error_status import ErrorStatus

logger = logging.getLogger(__name__)

# Define generic types for protocol input and output data
DataInType = TypeVar('DataInType')
DataOutType = TypeVar('DataOutType')

class Protocol(Generic[DataInType, DataOutType]):
    class InData:
        def __init__(self, cmd: str, data: Union[DataInType, bytes] = bytes(), crc: int = 0):
            self.cmd = cmd
            self.len = len(data) if isinstance(data, (bytes, bytearray)) else 1
            self.data = data
            self.crc = crc

    class OutData:
        def __init__(self, cmd: str, data: Union[DataOutType, bytes], crc: int = 0):
            self.cmd = cmd
            self.len = len(data) if isinstance(data, (bytes, bytearray)) else 1
            self.data = data
            self.crc = crc

    @staticmethod
    def encode_output(in_data: 'Protocol.InData') -> bytes:
        try:
            data_bytes = bytes(in_data.data)
            header = bytes([ord(in_data.cmd), in_data.len])
            crc = Protocol.calculate_crc(header + data_bytes)
            frame = base64.b64encode(header + crc.to_bytes(2, 'little') + data_bytes) + b'\r'
            logger.debug(f"Encoded frame: {frame}")
            return frame
        except Exception as e:
            logger.error(f"Encoding error: {e}")
            return b""

    @staticmethod
    def decode_frame(instr: bytes) -> 'Protocol.OutData':
        """Decodes a frame and checks its integrity. Raises ValueError if it is invalid."""
        logger.debug(f"Received response: {instr}")
        decoded_bytes = base64.b64decode(instr.strip(), validate=True)
        if len(decoded_bytes) < 4:
            raise ValueError("Frame too short")

        cmd = chr(decoded_bytes[0])
        data_len = decoded_bytes[1]
        crc = int.from_bytes(decoded_bytes[2:4], 'little')
        data = decoded_bytes[4:]
        if data_len != len(data):
            raise ValueError(f"Wrong frame length: {len(data)}, expected {data_len}")

        # Firmware and bootloader without the CRC support always send 0
        if crc != 0 and crc != Protocol.calculate_crc(decoded_bytes[:2] + data):
            raise ValueError("Wrong CRC")

        logger.debug(f"Decoded data: cmd={cmd}, data_len={data_len}, crc={crc}")
        return Protocol.OutData(cmd, data, crc)

    @staticmethod
    def decode_response(instr: bytes) -> Optional[Union[DataOutType, bytes]]:
        try:
            return Protocol.decode_frame(instr).data
        except Exception as e:
            logger.error(f"Decoding error: {e}")
            return None

    @staticmethod
    def calculate_crc(data: bytes) -> int:
        """CRC-16/CCITT-FALSE of cmd, len and data."""
        return binascii.crc_hqx(data, 0xFFFF)

class BaseProtocolMessage:
    cmd = None  # Command character, the response has the same one

    def matches_response(self, frame: 'Protocol.OutData') -> bool:
        """Checks if the frame is a response to this message, not to an earlier one."""
        return frame.cmd == self.cmd

    def send_request(self):
        raise NotImplementedError

    def parse_response(self, response_bytes):
        raise NotImplementedError


class FirmwareInfoRequest(BaseProtocolMessage):
    cmd = 'v'

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd)
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        if decoded:
            data = FirmwareInfo()
            data.fromByteArray(decoded)
            return data
        return None


class MonitoringDataRequest(BaseProtocolMessage):
    cmd = 'm'

    def __init__(self, channel):
        self.channel = channel

    def matches_response(self, frame):
        # Channel is the 7th byte of MonitoringData
        return super().matches_response(frame) and frame.data[6:7] == bytes([self.channel])

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd, data=self.channel.to_bytes(1, 'little'))
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        if decoded:
            data = MonitoringData()
            data.fromByteArray(decoded)
            return data
        return None


class RemoteControlRequest(BaseProtocolMessage):
    cmd = 'l'

    def __init__(self, data: RemoteControlData):
        self.data = data
        
    def send_request(self):
        data = self.data.toByteArray()
        cmd_str = Protocol.InData(cmd=self.cmd, data=data)
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        # The response has no data
        return decoded is not None


class I2CBusScanRequest(BaseProtocolMessage):
    cmd = 's'

    def __init__(self, address):
        self.address = address

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd, data=self.address.to_bytes(1, 'little'))
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        return bool.from_bytes(decoded, 'little') if decoded else False

    
class ResetDeviceRequest(BaseProtocolMessage):
    cmd = 'r'

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd)
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        # We assume success if any response is returned
        decoded = Protocol.decode_response(response_bytes)
        return decoded is not None


class UploadFirmwareRequest(BaseProtocolMessage):
    cmd = 'u'

    def __init__(self, data: bytes, ptr: int):
        self.data = data
        self.ptr = ptr
        self.length = len(data)

    def send_request(self):
        data = (
            self.ptr.to_bytes(4, 'little') +
            self.length.to_bytes(2, 'little') +
            self.data
        )
        cmd_str = Protocol.InData(cmd=self.cmd, data=data)
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        return bool.from_bytes(decoded, 'little') if decoded else False
    
    
class GetChannelSettingsRequest(BaseProtocolMessage):
    cmd = 'c'

    def __init__(self, channel):
        self.channel = channel

    def matches_response(self, frame):
        # Channel is the first byte of ChannelSettings
        return super().matches_response(frame) and frame.data[:1] == bytes([self.channel])

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd, data=self.channel.to_bytes(1, 'little'))
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        if decoded:
            data = ChannelSettings()
            data.fromByteArray(decoded)
            return data
        return None


class UpdateChannelSettingsRequest(BaseProtocolMessage):
    cmd = 'C'

    def __init__(self, channel_settings: ChannelSettings):
        self.settings = channel_settings

    def send_request(self):
        data = self.settings.toByteArray()
        cmd_str = Protocol.InData(cmd=self.cmd, data=data)
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        return decoded  # Could be interpreted further if needed

class StatusDataRequest(BaseProtocolMessage):
    cmd = 'S'

    def __init__(self):
        self.status = StatusData()

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd)  # 'S' for status
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        if decoded:
            self.status.fromByteArray(decoded)
            return self.status
        return None
    
class ErrorStatusRequest(BaseProtocolMessage):
    cmd = 'e'

    def __init__(self):
        self.status = ErrorStatus()

    def send_request(self):
        cmd_str = Protocol.InData(cmd=self.cmd)  # 'E' for error status
        return Protocol.encode_output(cmd_str)

    def parse_response(self, response_bytes):
        decoded = Protocol.decode_response(response_bytes)
        if decoded:
            self.status.fromByteArray(decoded)
            return self.status
        return None