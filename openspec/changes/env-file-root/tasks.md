# 任務
- [x] 1.1 驗收：`tests/test_env_file.py`（根 .env 跨 cwd 讀到、優先序、範例檔不釘模型）、`ops/tests/test_doctor.py::test_env_value_reads_root_dotenv_after_environment`
- [x] 2.1 `config.py` `ENV_FILES`；`conftest.py` 關 env_file；`ops/doctor.py` `env_value()`；`.env.example`
- [x] 3.1 變異實錄：`ENV_FILES` 改回只讀工作目錄 → test_env_file 1 failed
- [x] 3.2 `make gate-pr` rc=0（gateway 1100、ops 308、web 245、openspec 31）
- [ ] 3.3 評審（未派，待負責人）
