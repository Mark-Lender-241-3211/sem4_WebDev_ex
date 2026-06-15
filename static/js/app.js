const markdownEditors = [];

document.querySelectorAll("textarea.markdown-editor").forEach((textarea) => {
  const editor = new EasyMDE({
    element: textarea,
    spellChecker: false,
    status: false,
    minHeight: "220px",
  });
  markdownEditors.push(editor);
});

document.querySelectorAll("form").forEach((form) => {
  form.addEventListener("submit", () => {
    markdownEditors.forEach((editor) => editor.codemirror.save());
  });
});
