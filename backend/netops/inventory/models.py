"""Wave 1 的模型全部映射 nexora 库中的既有表（managed = False）。

表结构由 ``netops.core.migrations.0001_nexora_schema`` 的 RunSQL 基线建立，
模型只用于查询与序列化，不参与 DDL。
"""