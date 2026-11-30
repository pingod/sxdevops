"""把 netops.* 应用固定在 ``netops`` 数据库别名上。"""

NETOPS_APP_LABELS = frozenset({
    'netops_core',
    'netops_inventory',
    'netops_config',
})


class NetopsDatabaseRouter:
    """netops 应用只读写 nexora 库；其他应用不写入 nexora 库。"""

    def db_for_read(self, model, **hints):
        if model._meta.app_label in NETOPS_APP_LABELS:
            return 'netops'
        return None

    def db_for_write(self, model, **hints):
        if model._meta.app_label in NETOPS_APP_LABELS:
            return 'netops'
        return None

    def allow_relation(self, obj1, obj2, **hints):
        labels = {obj1._meta.app_label, obj2._meta.app_label}
        if labels & NETOPS_APP_LABELS:
            return labels <= NETOPS_APP_LABELS
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label in NETOPS_APP_LABELS:
            return db == 'netops'
        return db != 'netops'