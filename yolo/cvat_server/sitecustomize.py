"""Register IHV media types before CVAT initializes Django."""

# sitecustomize runs before Django and CVAT dependencies are initialized.
# CVAT uses this same standard-library registry after its own MIME file is
# loaded, so importing it directly avoids a premature Django import.
import mimetypes

mimetypes.add_type("video/mp4", ".insv")
