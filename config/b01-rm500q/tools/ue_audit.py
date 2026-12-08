import re,time
def exchange(port, command, timeout=5):
    port.reset_input_buffer()
    port.write((command+'\r').encode('ascii'))
    port.flush()
    response = bytearray()
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        response.extend(port.read(port.in_waiting or 1))
        if re.search(rb'(?:^|\r?\n)(?:OK|ERROR|\+CME ERROR:[^\r\n]*)\r?\n', response):
            break
    return response.decode('utf-8', errors='replace')
