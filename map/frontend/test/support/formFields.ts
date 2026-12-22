/** Find the form controls of the field capture and Scout forms by their visible captions. */

/**
 * Return the input, select, or text area inside the `.auth-field` label whose caption span has
 * exactly the given text. Search the whole page, or only inside a given element.
 */
export function captionedField<T extends HTMLElement>(
  caption: string,
  scope: ParentNode = document,
): T {
  const span = [...scope.querySelectorAll(".auth-field > span")].find(
    (item) => item.textContent === caption,
  );
  const control = span?.parentElement?.querySelector("input, select, textarea");
  if (!control) throw new Error(`no field ${caption}`);
  return control as T;
}
