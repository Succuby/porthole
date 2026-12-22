# Exit code 1 = Porthole is running, 0 = not running.
# Uses the app's named mutex (fast); WMI process queries take ~20 s on this PC.
try {
    [Threading.Mutex]::OpenExisting('Global\UltronScreenApp').Dispose()
    exit 1
} catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    if ($e -is [Threading.WaitHandleCannotBeOpenedException]) { exit 0 }
    exit 1   # exists but access denied = running
}
