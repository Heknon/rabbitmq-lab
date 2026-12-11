@sbx3 rabbitmq-diagnostics ping
@sbx3 rabbitmq-diagnostics check_running # may fail
@sbx2 rabbitmq-diagnostics check_local_alarms # may fail
@sbx2 rabbitmqctl set_vm_memory_high_watermark 0.4
@sbx1 lab connect sbx3
sleep 25
