# HTML Editor — Implementation Detail

This document describes the raw-HTML editor used on the vacation summary screen (`/vacations/<pk>/summary/`). The goal is to give another Claude Code instance enough detail to replicate the same pattern in a different Django project (e.g., a blog).

---

## Overview

No third-party rich-text library (Quill, TinyMCE, Trix, etc.). The editor is a plain `<textarea>` that accepts raw HTML, paired with a live preview `<iframe>`. A toolbar of small buttons inserts HTML snippets at the cursor. A modal-based media picker lets the user click a photo or video to insert a `<figure>` block.

**Why this approach:**
- Zero JS dependencies beyond Bootstrap 5
- User retains full HTML control
- Preview is instant and pixel-accurate (iframe uses the same CSS as the public page)
- Easy to extend — adding a new toolbar button is one function call

---

## Files

| File | Role |
|---|---|
| `planner/models.py` | `VacationSummary` model — stores raw HTML in `content` field |
| `planner/views.py` | `VacationSummaryEditView`, `SummaryItineraryTemplateView`, `PublishSummaryView` |
| `templates/planner/vacation_summary_edit.html` | Editor UI — textarea, toolbar, preview iframe, media modals |
| `templates/planner/published_summary.html` | Public read-only render of `summary.content` |

---

## Model

```python
class VacationSummary(models.Model):
    vacation = models.OneToOneField('Vacation', on_delete=models.CASCADE, related_name='summary')
    content = models.TextField(blank=True)          # raw HTML written by user
    published_token = models.UUIDField(null=True, blank=True, unique=True, default=None)
    published_html = models.TextField(blank=True)   # snapshot written at publish time (kept for cache/fallback)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
```

For a blog, replace `vacation` FK with `post` (or whatever the parent object is). Only `content`, `published_token`, and `published_at` are essential.

---

## Views

### `VacationSummaryEditView` (GET + POST)

```python
class VacationSummaryEditView(LoginRequiredMixin, View):
    def get(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        summary, _ = VacationSummary.objects.get_or_create(vacation=vacation)
        photos = DayPhoto.objects.filter(vacation=vacation).order_by('uploaded_at')
        videos = TripVideo.objects.filter(vacation=vacation).order_by('uploaded_at')
        return render(request, 'planner/vacation_summary_edit.html', {
            'vacation': vacation,
            'summary': summary,
            'photos': photos,
            'videos': videos,
        })

    def post(self, request, pk):
        vacation = get_object_or_404(Vacation, pk=pk)
        if vacation.user != request.user:
            raise PermissionDenied
        summary, _ = VacationSummary.objects.get_or_create(vacation=vacation)
        summary.content = request.POST.get('content', '')
        summary.save(update_fields=['content', 'updated_at'])
        messages.success(request, 'Summary saved.')
        return redirect('vacation_summary', pk=vacation.pk)
```

Key points:
- `get_or_create` so the summary row always exists on first visit
- POST saves the raw HTML string directly — no sanitization (private/trusted user only)
- If you expose this to untrusted users, sanitize with `bleach` or similar before saving

### `SummaryItineraryTemplateView` (POST → JSON)

Generates a starter HTML document from structured itinerary data and returns it as JSON. The frontend replaces the textarea value with `data.html`.

```python
class SummaryItineraryTemplateView(LoginRequiredMixin, View):
    def post(self, request, pk):
        # ... build HTML string from day/journal data ...
        return JsonResponse({'html': ''.join(parts)})
```

For a blog, this endpoint can be omitted or replaced with a "generate from outline" endpoint that takes a list of section titles and returns stub HTML.

### `PublishSummaryView` (POST)

- Assigns a UUID token if not already set
- Calls `render_to_string` to snapshot the public template into `published_html`
- Sets `published_at`

The public view (`PublicSummaryView`) serves the template **dynamically** (not from `published_html`), so template changes are always live without re-publishing. The `published_html` snapshot is kept as a fallback/cache only.

---

## URLs

```python
path('vacations/<int:pk>/summary/', views.VacationSummaryEditView.as_view(), name='vacation_summary'),
path('vacations/<int:pk>/summary/generate/', views.SummaryItineraryTemplateView.as_view(), name='summary_generate'),
path('vacations/<int:pk>/summary/publish/', views.PublishSummaryView.as_view(), name='summary_publish'),
path('vacations/<int:pk>/summary/unpublish/', views.UnpublishSummaryView.as_view(), name='summary_unpublish'),
path('summary/<uuid:token>/', views.PublicSummaryView.as_view(), name='summary_public'),
```

---

## Template — Editor Layout

The editor uses a side-by-side flex layout: editor pane (left) + preview pane (right). On narrow screens they stack vertically.

```css
.editor-wrap {
    display: flex;
    gap: 1rem;
    height: calc(100vh - 220px);
    min-height: 480px;
}
.editor-pane  { display: flex; flex-direction: column; flex: 1 1 50%; }
.preview-pane { flex: 1 1 50%; display: flex; flex-direction: column; }

#summaryContent {
    flex: 1;
    resize: none;
    font-family: 'Courier New', monospace;
    font-size: .875rem;
    line-height: 1.6;
    border-radius: 0 0 .375rem .375rem;
}
#previewFrame {
    flex: 1;
    border: 1px solid var(--bs-border-color);
    border-radius: 0 0 .375rem .375rem;
    background: #fff;
}

@media (max-width: 900px) {
    .editor-wrap  { flex-direction: column; height: auto; }
    .editor-pane  { height: 50vh; }
    .preview-pane { height: 50vh; }
}
```

The textarea is a standard Bootstrap `form-control` inside a `<form id="summaryForm" method="post">`. The Save button uses `form="summaryForm"` so it can live outside the form tag in the header bar.

---

## Toolbar

Plain Bootstrap buttons that call JS functions. No libraries.

```html
<div class="toolbar card-header d-flex flex-wrap gap-1 align-items-center border rounded-top p-2">
  <button type="button" class="btn btn-sm btn-outline-secondary" onclick="fmt('bold')">
    <i class="bi bi-type-bold"></i>
  </button>
  <button type="button" class="btn btn-sm btn-outline-secondary" onclick="fmt('italic')">
    <i class="bi bi-type-italic"></i>
  </button>

  <!-- Heading dropdown -->
  <div class="dropdown">
    <button type="button" class="btn btn-sm btn-outline-secondary dropdown-toggle"
            data-bs-toggle="dropdown">H</button>
    <ul class="dropdown-menu">
      <li><a class="dropdown-item" href="#" onclick="wrap('h2');return false;">Heading 2</a></li>
      <li><a class="dropdown-item" href="#" onclick="wrap('h3');return false;">Heading 3</a></li>
      <li><a class="dropdown-item" href="#" onclick="wrap('h4');return false;">Heading 4</a></li>
    </ul>
  </div>

  <button type="button" class="btn btn-sm btn-outline-secondary" onclick="wrap('p')">
    <i class="bi bi-paragraph"></i>
  </button>
  <button type="button" class="btn btn-sm btn-outline-secondary" onclick="insertHr()">
    <i class="bi bi-dash-lg"></i>
  </button>

  <div class="vr mx-1"></div>

  <!-- Media — opens Bootstrap modals -->
  <button type="button" class="btn btn-sm btn-outline-primary"
          data-bs-toggle="modal" data-bs-target="#photoPickerModal">
    <i class="bi bi-image me-1"></i>Photo
  </button>
  <button type="button" class="btn btn-sm btn-outline-primary"
          data-bs-toggle="modal" data-bs-target="#videoPickerModal">
    <i class="bi bi-camera-video me-1"></i>Video
  </button>
</div>
```

For a blog, keep the same structure. Replace "Photo/Video" buttons with whatever media types the blog supports (images, embeds, code blocks, etc.).

---

## JavaScript — Core Helpers

```javascript
const ta = document.getElementById('summaryContent');

// Get current selection range and text
function getSelection() {
    const start = ta.selectionStart, end = ta.selectionEnd;
    return { start, end, text: ta.value.substring(start, end) };
}

// Replace selected text with newText, move cursor to end of replacement
function replaceSelection(newText) {
    const s = getSelection();
    ta.value = ta.value.substring(0, s.start) + newText + ta.value.substring(s.end);
    ta.selectionStart = ta.selectionEnd = s.start + newText.length;
    ta.focus();
    updatePreview();
}

// Insert text at cursor (no selection needed)
function insertAtCursor(text) {
    const pos = ta.selectionStart;
    ta.value = ta.value.substring(0, pos) + text + ta.value.substring(pos);
    ta.selectionStart = ta.selectionEnd = pos + text.length;
    ta.focus();
    updatePreview();
}

// Wrap selection in an inline tag (bold/italic), or insert placeholder
window.fmt = function (tag) {
    const s = getSelection();
    if (s.text) {
        const t = tag === 'bold' ? 'strong' : tag === 'italic' ? 'em' : tag;
        replaceSelection(`<${t}>${s.text}</${t}>`);
    } else {
        const ph = tag === 'bold' ? 'bold text' : 'italic text';
        const t  = tag === 'bold' ? 'strong' : 'em';
        insertAtCursor(`<${t}>${ph}</${t}>`);
    }
};

// Wrap selection in a block tag (h2, h3, p, etc.)
window.wrap = function (tag) {
    const s = getSelection();
    const inner = s.text || (tag.startsWith('h') ? 'Heading' : 'Paragraph text');
    replaceSelection(`<${tag}>${inner}</${tag}>\n`);
};

window.insertHr = function () { insertAtCursor('\n<hr>\n'); };
```

---

## JavaScript — Live Preview

The preview iframe is rewritten on every keystroke. `doc.write()` is intentional here — it replaces the full document, which is the simplest way to guarantee the preview is always a clean render of the current textarea value.

```javascript
const frame = document.getElementById('previewFrame');

// Inline CSS that mimics the public page styling
const PREVIEW_CSS = `
  body { font-family: 'Georgia', serif; padding: 1.5rem; color: #1a1a2e; line-height: 1.7; }
  h1,h2,h3,h4 { font-family: Georgia, serif; color: #1a1a2e; margin-top: 1.5em; }
  h2 { font-size: 1.5rem; border-bottom: 1px solid #eee; padding-bottom: .25rem; }
  img { max-width: 100%; height: auto; border-radius: 4px; display: block; margin: .75rem auto; }
  video { max-width: 100%; border-radius: 4px; display: block; margin: .75rem auto; }
  figure { margin: 1rem 0; }
  figcaption { font-size: .85rem; color: #888; text-align: center; margin-top: .35rem; }
  hr { border: none; border-top: 1px solid #e0e0e0; margin: 1.5rem 0; }
`;

function updatePreview() {
    const doc = frame.contentDocument || frame.contentWindow.document;
    doc.open();
    doc.write(`<!DOCTYPE html><html><head><meta charset="UTF-8">
        <style>${PREVIEW_CSS}</style></head><body>${ta.value}</body></html>`);
    doc.close();
}

ta.addEventListener('input', updatePreview);
updatePreview(); // render initial value on page load
```

**Key detail:** The `PREVIEW_CSS` should mirror the actual CSS used on the public-facing render template. Keep them in sync — if you update font or heading styles on the public page, update `PREVIEW_CSS` too.

---

## JavaScript — Media Insert (Photo Picker)

Photos are pre-rendered in a Bootstrap modal grid. Clicking one inserts a `<figure>` block into the textarea at the current cursor position. Checkboxes control whether caption and/or comment are included in the `<figcaption>`.

```javascript
document.querySelectorAll('.photo-pick-item').forEach(item => {
    item.addEventListener('click', function () {
        const url     = this.dataset.url;
        const caption = this.dataset.caption;
        const comment = this.dataset.comment;
        const withCaption = document.getElementById('photoWithCaption').checked;
        const withComment = document.getElementById('photoWithComment').checked;

        let html = `<figure>\n  <img src="${url}" alt="${caption || ''}">\n`;
        const parts = [];
        if (withCaption && caption) parts.push(caption);
        if (withComment && comment) parts.push(comment);
        if (parts.length) html += `  <figcaption>${parts.join(' — ')}</figcaption>\n`;
        html += `</figure>\n`;

        insertAtCursor(html);
        bootstrap.Modal.getInstance(document.getElementById('photoPickerModal')).hide();
    });
});
```

The photo data comes from the Django template context — each item is rendered with `data-url`, `data-caption`, `data-comment` attributes:

```html
<div class="photo-pick-item"
     data-url="{{ photo.image.url }}"
     data-caption="{{ photo.caption|escapejs }}"
     data-comment="{{ photo.comment|escapejs }}">
  <img src="{{ photo.image.url }}" style="width:100%;height:120px;object-fit:cover;">
</div>
```

**Note:** Use `|escapejs` on data attributes that go into JS string context (caption, comment). Do NOT use `|escapejs` on URL attributes — it escapes `/` to `\/` which breaks URLs.

Video insert follows the same pattern with `<video controls><source src="..."></video>` instead of `<img>`.

---

## Public Render Template

`published_summary.html` renders `summary.content` with `{{ summary.content|safe }}`. This trusts the HTML stored in `content` — appropriate for a private single-user app. For multi-user blogs, sanitize HTML server-side before storage.

The public template also has:
- A lightbox for clicking images (plain JS, no library)
- Auto-grouping of consecutive `<figure>` elements into a 3-column `.photo-grid` div

### Auto photo-grid JS (from `published_summary.html`):

```javascript
(function () {
    const body = document.querySelector('.summary-body');
    if (!body) return;
    const processed = new Set();
    Array.from(body.children).forEach(el => {
        if (el.tagName !== 'FIGURE' || processed.has(el)) return;
        const group = [el];
        let cur = el;
        while (true) {
            let sib = cur.nextSibling;
            // skip whitespace text nodes
            while (sib && sib.nodeType === 3 && !sib.textContent.trim()) sib = sib.nextSibling;
            if (!sib || sib.tagName !== 'FIGURE') break;
            group.push(sib);
            processed.add(sib);
            cur = sib;
        }
        if (group.length >= 2) {
            const grid = document.createElement('div');
            grid.className = 'photo-grid';
            el.parentNode.insertBefore(grid, el);
            group.forEach(fig => grid.appendChild(fig));
        }
        processed.add(el);
    });
})();
```

CSS for the grid:

```css
.summary-body .photo-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: .75rem;
    margin: 1.5rem 0;
    align-items: start;
}
.summary-body .photo-grid figure { margin: 0; }
.summary-body .photo-grid img { width: 100%; height: 200px; object-fit: cover; max-height: none; margin: 0; }
@media (max-width: 640px) {
    .summary-body .photo-grid { grid-template-columns: repeat(2, 1fr); }
}
```

Single `<figure>` elements (not adjacent to another `<figure>`) are left as-is — they render centered and full-width.

---

## Publish / Unpublish Flow

- **Publish**: POST to `/vacations/<pk>/summary/publish/` — generates UUID token, snapshots rendered HTML into `published_html`, sets `published_at`. Redirects back to editor with a "Published" badge.
- **Re-publish**: Same endpoint — overwrites snapshot. Button shown as a refresh icon next to the "Published" badge.
- **Unpublish**: POST to `/vacations/<pk>/summary/unpublish/` — clears token, published_html, published_at. Public URL immediately returns 404.
- **Public URL**: `GET /summary/<uuid:token>/` — served dynamically from template (not from `published_html` snapshot), so CSS/template changes are always live.

---

## Adapting to a Blog

Minimal changes needed:

1. **Model**: Replace `vacation` FK with `post` FK. Keep `content`, `published_token`, `published_at`, `updated_at`.
2. **Views**: Replace all `Vacation` references with `Post` (or your model). The save/publish/unpublish logic is identical.
3. **Template**: The editor HTML is self-contained. Remove "Photo/Video" picker if not needed; add whatever media pickers fit your blog's content.
4. **Preview CSS**: Update `PREVIEW_CSS` constant to match your blog's font and typography styles.
5. **Public template**: Replace `summary.content|safe` with your field name. Copy the auto photo-grid and lightbox JS if you want those features.
6. **Security**: If multiple users can edit (not just one trusted owner), sanitize `content` before saving — use `bleach` or `nh3` (Rust-backed, faster).

---

## Dependencies

- Bootstrap 5 (modals, dropdowns, buttons, grid)
- Bootstrap Icons (`bi-type-bold`, `bi-image`, etc.)
- No JS beyond what Bootstrap 5 includes
- No server-side HTML processing libraries (content is stored and rendered as-is)
