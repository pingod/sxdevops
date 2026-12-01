"""三维机房项目对象解析：从项目 JSON 提取设备/设施清单并导出 CSV。

项目 JSON 的 `objects` 同时包含墙体、门窗等结构件与机柜、PDU、UPS 等设备。
清单只导出设备与设施类型，保留项目内名称、平面坐标、尺寸、机柜 U 数与监控
绑定，供盘点、台账核对与 Excel 二次处理；墙体等结构件不计入设备清单。
"""
import csv
import io
import json

#: 计入设备清单的对象类型与中文标签。结构件（墙/柱/梁/门/窗/格栅）不导出。
DEVICE_TYPE_LABELS = {
    'cabinet': '机柜',
    'pdu': 'PDU',
    'ups': 'UPS',
    'battery': '蓄电池',
    'ac': '空调',
    'vent': '风口',
    'tray': '桥架',
    'aisle': '通道',
    'extinguisher': '灭火器',
}

MAX_NAME_LENGTH = 120

CSV_HEADERS = (
    '对象ID', '类型', '名称', 'X(mm)', 'Y(mm)', '旋转(°)',
    '宽(mm)', '深(mm)', '高(mm)', 'U数', '监控设备ID',
)


def _number(value):
    """只接受有限数值；布尔、字符串与 NaN 一律视为缺失。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value or value in (float('inf'), float('-inf')):
        return None
    return round(float(value), 2)


def _monitor_ids(props):
    monitor = props.get('monitor')
    if not isinstance(monitor, dict):
        return []
    ids = monitor.get('deviceIds')
    if not isinstance(ids, list):
        return []
    return sorted({item for item in ids if isinstance(item, int) and not isinstance(item, bool)})


def parse_objects(content):
    """解析项目 JSON，返回设备清单与按类型汇总。

    JSON 损坏时抛 ``ValueError``；单个对象结构异常时跳过该对象，不影响整份清单。
    """
    try:
        data = json.loads(content or '{}')
    except (TypeError, ValueError) as exc:
        raise ValueError('项目 JSON 无法解析') from exc
    if not isinstance(data, dict):
        raise ValueError('项目 JSON 根节点必须是对象')

    raw_objects = data.get('objects')
    if not isinstance(raw_objects, list):
        raw_objects = []

    items = []
    by_type = {}
    type_counts = {}
    monitored = 0
    monitor_devices = set()
    for obj in raw_objects:
        if not isinstance(obj, dict):
            continue
        obj_type = obj.get('type')
        if obj_type not in DEVICE_TYPE_LABELS:
            continue
        props = obj.get('props')
        if not isinstance(props, dict):
            props = {}
        type_counts[obj_type] = type_counts.get(obj_type, 0) + 1
        name = props.get('name')
        name = str(name).strip()[:MAX_NAME_LENGTH] if name not in (None, '') else ''
        if not name:
            name = f'{DEVICE_TYPE_LABELS[obj_type]}-{type_counts[obj_type]}'
        ids = _monitor_ids(props)
        if ids:
            monitored += 1
            monitor_devices.update(ids)
        items.append({
            'object_id': str(obj.get('id') or ''),
            'type': obj_type,
            'type_label': DEVICE_TYPE_LABELS[obj_type],
            'name': name,
            'x': _number(obj.get('x')),
            'y': _number(obj.get('y')),
            'rotation': _number(obj.get('rotation')),
            'width': _number(props.get('w')),
            'depth': _number(props.get('d')),
            'height': _number(props.get('h')),
            'u_capacity': _number(props.get('u')),
            'monitor_device_ids': ids,
            'monitored': bool(ids),
        })
        by_type[obj_type] = by_type.get(obj_type, 0) + 1

    project_name = data.get('name')
    if not isinstance(project_name, str):
        project_name = ''
    return {
        'project_name': project_name.strip()[:MAX_NAME_LENGTH],
        'items': items,
        'summary': {
            'total': len(items),
            'by_type': by_type,
            'monitored': monitored,
            'monitor_device_count': len(monitor_devices),
        },
    }


def _cell(value):
    return '' if value is None else value


def render_csv(payload):
    """把清单渲染为 CSV；带 BOM 便于 Excel 直接识别 UTF-8。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADERS)
    for item in payload.get('items') or []:
        writer.writerow([
            item['object_id'],
            item['type_label'],
            item['name'],
            _cell(item['x']),
            _cell(item['y']),
            _cell(item['rotation']),
            _cell(item['width']),
            _cell(item['depth']),
            _cell(item['height']),
            _cell(item['u_capacity']),
            ' '.join(str(device_id) for device_id in item['monitor_device_ids']),
        ])
    return "\ufeff" + buffer.getvalue()
