// ============================================================
// 图书馆管理系统 - 前端脚本
// 功能：统一确认对话框、自动关闭提示、主题切换辅助
// ============================================================

document.addEventListener('DOMContentLoaded', function () {

    // --------------------------------------------------------
    // 1) 通用确认对话框：给按钮添加 data-confirm 属性即可
    //   <button data-confirm="确认删除吗？" data-confirm-title="删除确认">
    // 也兼容老的 onclick="return confirm(...)" 写法
    // --------------------------------------------------------
    function bindConfirmTriggers() {
        // a) 按钮/链接级别确认：data-confirm 属性
        document.querySelectorAll('[data-confirm]').forEach(function (el) {
            // 避免重复绑定
            if (el.dataset.confirmBound === '1') return;
            el.dataset.confirmBound = '1';

            // 捕获 click，展示 Modal 后再决定是否继续
            el.addEventListener('click', function (e) {
                // 如果元素在 form 中或自身为表单提交按钮，拦截表单提交
                var msg = el.getAttribute('data-confirm') || '确认执行此操作吗？';
                var title = el.getAttribute('data-confirm-title') || '请确认操作';
                var okText = el.getAttribute('data-confirm-ok') || '确认';
                var danger = el.getAttribute('data-confirm-danger') === '1';

                e.preventDefault();
                e.stopPropagation();

                showConfirmModal({
                    title: title,
                    message: msg,
                    okText: okText,
                    danger: danger,
                    onConfirm: function () {
                        // 场景 1：普通链接 <a href>
                        if (el.tagName === 'A' && el.getAttribute('href')) {
                            window.location.href = el.getAttribute('href');
                            return;
                        }
                        // 场景 2：按钮在表单中（或按钮本身是 submit）→ 提交表单
                        var form = el.closest('form');
                        if (form) {
                            form.dataset.confirmed = 'true';
                            form.submit();
                            return;
                        }
                        // 场景 3：其他（触发原元素的原生 click）
                        var ev = document.createEvent('MouseEvents');
                        ev.initEvent('click', true, true);
                        el.dispatchEvent(ev);
                    }
                });
            });
        });

        // b) 表单级 onsubmit="return confirm(...)" → 老写法兼容升级为 Modal
        document.querySelectorAll('form[onsubmit*="confirm"]').forEach(function (form) {
            if (form.dataset.confirmBound === '1') return;
            form.dataset.confirmBound = '1';

            // 提取 confirm(...) 中的文字
            var match = form.getAttribute('onsubmit').match(/confirm\(\s*['"]([^'"]+)['"]\s*\)/);
            var msg = match ? match[1] : '确认执行此操作吗？';
            // 移除原生 onsubmit，改用自定义逻辑
            form.removeAttribute('onsubmit');

            form.addEventListener('submit', function (e) {
                if (form.dataset.confirmed === 'true') return; // 放行
                e.preventDefault();
                showConfirmModal({
                    title: '请确认操作',
                    message: msg,
                    okText: '确认',
                    danger: msg.indexOf('删除') >= 0 || msg.indexOf('冻结') >= 0,
                    onConfirm: function () {
                        form.dataset.confirmed = 'true';
                        form.submit();
                    }
                });
            });
        });
    }

    // --------------------------------------------------------
    // 2) 弹出确认 Modal（Bootstrap 5 Modal）
    //    用法：showConfirmModal({ title, message, okText, danger, onConfirm })
    // --------------------------------------------------------
    function showConfirmModal(opts) {
        var modal = document.getElementById('confirmModal');
        if (!modal) {
            // 回退：原生 confirm（极端情况，Modal 还没注入）
            if (confirm(opts.message)) opts.onConfirm();
            return;
        }

        // 填充文本
        modal.querySelector('.confirm-title').textContent = opts.title || '请确认操作';
        modal.querySelector('.confirm-message').innerHTML = opts.message || '确认执行吗？';
        var okBtn = modal.querySelector('.confirm-ok');
        okBtn.textContent = opts.okText || '确认';

        // 按钮风格：危险 → 红色；普通 → 绿色
        if (opts.danger) {
            okBtn.className = 'btn confirm-ok';
            okBtn.style.background = 'linear-gradient(135deg, #d97777 0%, #a84848 100%)';
            okBtn.style.color = '#fff';
            okBtn.style.boxShadow = '0 4px 14px rgba(217,119,119,0.35)';
        } else {
            okBtn.className = 'btn confirm-ok';
            okBtn.style.background = 'linear-gradient(135deg, #5fa87c 0%, #2d6b47 100%)';
            okBtn.style.color = '#fff';
            okBtn.style.boxShadow = '0 4px 14px rgba(45,107,71,0.3)';
        }
        okBtn.style.border = 'none';
        okBtn.style.padding = '0.5rem 1.4rem';
        okBtn.style.borderRadius = '10px';
        okBtn.style.fontWeight = '500';

        // 绑定一次性确认回调
        okBtn.onclick = function () {
            try { bootstrap.Modal.getInstance(modal).hide(); } catch (e) { }
            opts.onConfirm && opts.onConfirm();
        };

        // 显示 Modal
        var bsModal = bootstrap.Modal.getOrCreateInstance(modal);
        bsModal.show();

        // 让确认按钮获得焦点，方便按 Enter
        setTimeout(function () { okBtn.focus(); }, 200);
    }

    // 绑定全部确认触发器
    bindConfirmTriggers();

    // 暴露到全局，供模板中的 JS 手动调用
    window.showConfirmModal = showConfirmModal;

    // --------------------------------------------------------
    // 3) 自动关闭提示（成功/信息类提示）
    // --------------------------------------------------------
    window.setTimeout(function () {
        document.querySelectorAll('.alert.alert-success, .alert.alert-info').forEach(function (el) {
            var closeBtn = el.querySelector('.btn-close');
            if (closeBtn) closeBtn.click();
        });
    }, 4000);

    // --------------------------------------------------------
    // 4) 仪表盘数据图表的 tooltip / 小优化
    // --------------------------------------------------------
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {
        try { new bootstrap.Tooltip(el); } catch (e) { /* ignore */ }
    });
});
