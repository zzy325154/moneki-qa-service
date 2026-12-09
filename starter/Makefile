# 经营看板 + 问答服务
# 换数据或知识库：make rebuild DATA_DIR=/path/data KB_DIR=/path/kb

# venv 里的解释器：Linux/macOS 在 .venv/bin，Windows 在 .venv/Scripts。
PY ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; \
	elif [ -x .venv/Scripts/python.exe ]; then echo .venv/Scripts/python.exe; \
	else echo python3.12; fi)
PORT ?= 8000
export DATA_DIR KB_DIR VAR_DIR LLM_BASE_URL LLM_API_KEY LLM_MODEL

.PHONY: setup rebuild run test clean

setup:          ## 建虚拟环境并装依赖（有 uv 用 uv，没有就用 venv+pip）
	@if command -v uv >/dev/null 2>&1; then \
		uv venv --python 3.12 && uv pip install --python $(PY) -r requirements.txt; \
	else \
		python3.12 -m venv .venv && $(PY) -m pip install -r requirements.txt; \
	fi

rebuild:        ## 从 DATA_DIR 与 KB_DIR 重建清洗表和检索索引
	$(PY) -m kbqa.rebuild

run:            ## 启动服务，默认 8000 端口
	$(PY) -m uvicorn kbqa.server:app --host 127.0.0.1 --port $(PORT)

test:           ## 跑测试
	$(PY) -m pytest tests -q

clean:          ## 删掉清洗表与索引缓存
	rm -rf var
