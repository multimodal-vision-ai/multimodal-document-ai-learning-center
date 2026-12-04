/* Shared navigation for compact E02–E04 lesson and experiment previews. */
(function () {
  'use strict';
  function bindLessonGroups() {
    document.querySelectorAll('[data-mvai-lesson-group]').forEach(function (root) {
      var buttons = Array.from(root.querySelectorAll('[data-mvai-lesson-target]'));
      if (!buttons.length) return;
      var preview = root.querySelector('[data-mvai-lesson-preview]') || root;
      function select(button) {
        var id = button.getAttribute('data-mvai-lesson-target');
        buttons.forEach(function (item) {
          var active = item === button;
          item.classList.toggle('active', active);
          item.setAttribute('aria-selected', String(active));
        });
        preview.querySelectorAll(':scope > .chapter').forEach(function (section) {
          section.classList.toggle('active', section.id === id);
          section.setAttribute('aria-hidden', String(section.id !== id));
        });
        root.setAttribute('data-active-lesson', id);
        var count = root.querySelector('[data-mvai-current-lesson]');
        if (count) count.textContent = button.querySelector('strong')?.textContent || '';
      }
      buttons.forEach(function (button) {
        button.addEventListener('click', function () { select(button); });
      });
      select(buttons.find(function (button) { return button.classList.contains('active'); }) || buttons[0]);
    });
  }
  function bindPreviewGroups() {
    document.querySelectorAll('[data-mvai-preview-group]').forEach(function (root) {
      var buttons = Array.from(root.querySelectorAll('[data-mvai-preview-item]'));
      var panel = root.querySelector('[data-mvai-preview-panel]');
      if (!buttons.length || !panel) return;
      var title = panel.querySelector('[data-preview-title]');
      var description = panel.querySelector('[data-preview-description]');
      var focus = panel.querySelector('[data-preview-focus]');
      var link = panel.querySelector('[data-preview-link]');
      var image = panel.querySelector('[data-preview-image]');
      var caption = panel.querySelector('[data-preview-caption]');
      var current = panel.querySelector('[data-preview-current]');
      function select(button) {
        buttons.forEach(function (item) {
          var active = item === button;
          item.classList.toggle('active', active);
          item.setAttribute('aria-selected', String(active));
        });
        if (title) title.textContent = button.dataset.previewTitle || '';
        if (description) description.textContent = button.dataset.previewDescription || '';
        if (focus) {
          focus.textContent = button.dataset.previewFocus || '';
          focus.parentElement.hidden = !button.dataset.previewFocus;
        }
        if (link) {
          link.href = button.dataset.previewHref || '#';
          link.textContent = button.dataset.previewAction || '进入本实验';
        }
        if (image) {
          image.src = button.dataset.previewImage || '';
          image.alt = button.dataset.previewAlt || '';
        }
        if (caption) caption.textContent = button.dataset.previewCaption || '';
        if (current) current.textContent = '当前实验 · ' + (button.querySelector('.number')?.textContent || '');
        root.setAttribute('data-active-preview', button.dataset.previewId || '');
      }
      buttons.forEach(function (button) {
        button.addEventListener('click', function () { select(button); });
      });
      select(buttons.find(function (button) { return button.classList.contains('active'); }) || buttons[0]);
    });
  }
  bindLessonGroups();
  bindPreviewGroups();
})();
