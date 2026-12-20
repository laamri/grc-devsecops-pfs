-- Forward only fixed event classes and metadata extracted from the log file name.
function sanitize(tag, timestamp, record)
    local k = record.kubernetes
    if type(k) ~= "table" or (k.namespace_name ~= "pfs" and k.namespace_name ~= "kube-system")
        or type(k.pod_name) ~= "string" or type(k.container_name) ~= "string"
        or not k.pod_name:match("^[a-z0-9][a-z0-9.%-]*$")
        or not k.container_name:match("^[a-z0-9][a-z0-9%-]*$") then
        return -1, timestamp, record
    end

    local line = type(record.log) == "string" and record.log or ""
    local stream = record.stream == "stderr" and "stderr" or "stdout"
    local level = stream == "stderr" and "unknown" or "info"
    local event = "container_log"
    local emitted_level = line:upper():match("^(%u+):")
    local mongo_level = line:match('^%s*{.-"s"%s*:%s*"([IWEF])"')
    if emitted_level == "ERROR" or emitted_level == "CRITICAL" or emitted_level == "FATAL"
        or mongo_level == "E" or mongo_level == "F" then
        level = "error"
    elseif emitted_level == "WARN" or emitted_level == "WARNING" or mongo_level == "W" then
        level = "warn"
    elseif emitted_level == "INFO" or mongo_level == "I" then
        level = "info"
    end

    local status = tonumber(line:match('^INFO:%s+.-"[%u]+ .- HTTP/%d[%d%.]*"%s+(%d%d%d)%f[%D]'))
    if status and status >= 100 and status < 600 then
        event = "http_access"
        if status >= 500 then
            level = "error"
        elseif status >= 400 then
            level = "warn"
        end
    else
        status = nil
    end

    return 2, timestamp, {
        namespace = k.namespace_name,
        pod = k.pod_name,
        container = k.container_name,
        stream = stream,
        level = level,
        event = event,
        status = status
    }
end
