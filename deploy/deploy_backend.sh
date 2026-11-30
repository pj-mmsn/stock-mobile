#!/bin/bash
# ══════════════════════════════════════════════════════════════════
#  deploy_backend.sh —— 带冒烟测试和自动回滚的后端部署脚本
#
#  为什么有这个脚本：2026-11-30 事故
#    playbook.py 一个 `%` 未转义导致 /api/playbook 全程 500，网站整天不可用。
#    当时只验证了 `systemctl is-active`，没验证接口真的返回数据。
#
#  这个脚本强制流程：备份 → 部署 → 重启 → 冒烟测试 → 失败自动回滚
#
#  用法：
#    bash deploy_backend.sh                      # 部署 /opt/stock-mobile/backend 下所有已改文件
#    bash deploy_backend.sh playbook.py          # 只部署指定文件
#    bash deploy_backend.sh --no-rollback        # 不回滚（调试用）
# ══════════════════════════════════════════════════════════════════
set -u
cd /opt/stock-mobile/backend || exit 1

STAMP=$(date +%Y%m%d-%H%M%S)
BAKDIR="/opt/stock-mobile/backup/deploy-$STAMP"
ROLLBACK=1
FILES=()

for a in "$@"; do
  if [ "$a" = "--no-rollback" ]; then ROLLBACK=0
  else FILES+=("$a"); fi
done

mkdir -p "$BAKDIR"
echo "════════ 1) 备份到 $BAKDIR ════════"
if [ ${#FILES[@]} -eq 0 ]; then
  cp -a *.py "$BAKDIR"/ 2>/dev/null
  echo "  已备份全部 *.py ($(ls *.py 2>/dev/null | wc -l) 个)"
else
  for f in "${FILES[@]}"; do
    [ -f "$f" ] && cp -a "$f" "$BAKDIR"/ && echo "  备份 $f"
  done
fi

echo
echo "════════ 2) 语法检查 ════════"
SYNTAX_OK=1
if [ ${#FILES[@]} -eq 0 ]; then
  CHECK=($(ls *.py 2>/dev/null))
else
  CHECK=("${FILES[@]}")
fi
for f in "${CHECK[@]}"; do
  if ! /opt/stock-mobile/venv/bin/python -m py_compile "$f" 2>/tmp/pyc.err; then
    echo "  ✗ 语法错误 $f:"
    sed 's/^/      /' /tmp/pyc.err
    SYNTAX_OK=0
  fi
done
if [ $SYNTAX_OK -eq 0 ]; then
  echo "  ✗ 语法检查失败，中止部署"
  exit 1
fi
echo "  ✓ 语法通过"

echo
echo "════════ 3) 重启服务 ════════"
sudo rm -rf /opt/stock-mobile/backend/__pycache__
sudo systemctl restart stock-mobile
sleep 14
if [ "$(systemctl is-active stock-mobile)" != "active" ]; then
  echo "  ✗ 服务未启动"
  if [ $ROLLBACK -eq 1 ]; then
    echo "  [ROLLBACK] 恢复备份..."
    cp -a "$BAKDIR"/*.py /opt/stock-mobile/backend/ 2>/dev/null
    sudo rm -rf /opt/stock-mobile/backend/__pycache__
    sudo systemctl restart stock-mobile
    sleep 12
    echo "  [ROLLBACK] 完成，服务: $(systemctl is-active stock-mobile)"
  fi
  exit 1
fi
echo "  ✓ 服务 active"

echo
echo "════════ 4) 冒烟测试（关键步骤）════════"
if /opt/stock-mobile/venv/bin/python smoke_test.py; then
  echo
  echo "════════ ✅ 部署成功 ════════"
  echo "  备份保留在: $BAKDIR"
  exit 0
else
  echo
  echo "════════ ❌ 冒烟测试失败 ════════"
  if [ $ROLLBACK -eq 1 ]; then
    echo "  [ROLLBACK] 自动回滚到 $BAKDIR"
    cp -a "$BAKDIR"/*.py /opt/stock-mobile/backend/ 2>/dev/null
    sudo rm -rf /opt/stock-mobile/backend/__pycache__
    sudo systemctl restart stock-mobile
    sleep 14
    echo "  [ROLLBACK] 服务: $(systemctl is-active stock-mobile)"
    echo "  [ROLLBACK] 重新冒烟测试:"
    /opt/stock-mobile/venv/bin/python smoke_test.py || echo "  ⚠ 回滚后仍失败，需人工介入"
  else
    echo "  （--no-rollback 模式，未回滚）"
  fi
  exit 1
fi
