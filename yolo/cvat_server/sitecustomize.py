"""Apply IHV CVAT startup hooks before Django initializes."""

# sitecustomize runs before Django and CVAT dependencies are initialized.
# CVAT uses this same standard-library registry after its own MIME file is
# loaded, so importing it directly avoids a premature Django import.
import importlib.abc
import importlib.machinery
import mimetypes
import sys

mimetypes.add_type("video/mp4", ".insv")


class _CvatDataMetaPatchLoader(importlib.abc.Loader):
    """Patch CVAT 2.69's incomplete-import metadata edge case after import."""

    def __init__(self, delegate):
        self._delegate = delegate

    def create_module(self, spec):
        create_module = getattr(self._delegate, "create_module", None)
        return create_module(spec) if create_module else None

    def exec_module(self, module):
        self._delegate.exec_module(module)
        original = module.TaskViewSet.metadata

        def metadata(self, *args, **kwargs):
            try:
                return original(self, *args, **kwargs)
            except UnboundLocalError as error:
                # CVAT 2.69 leaves ``media`` undefined while an asynchronous
                # import has not assigned a media type yet. Return valid empty
                # metadata only for that transient state; preserve every other
                # UnboundLocalError as an actionable server failure.
                if "local variable 'media'" not in str(error):
                    raise

                db_task = self.get_object()
                if db_task.media_type is not None or db_task.data is None:
                    raise

                db_data = db_task.data
                db_data.frames = []
                db_data.chunks_updated_date = db_task.get_chunks_updated_date()
                db_data.chapters = None
                serializer = module.DataMetaReadSerializer(db_data, context={"task": db_task})
                return module.Response(serializer.data)

        # The DRF @action decorator stores routing metadata on the method.
        # Preserve it before replacing the method so the endpoint remains
        # registered after Django loads the patched module.
        metadata.__dict__.update(original.__dict__)
        metadata.__name__ = original.__name__
        metadata.__qualname__ = original.__qualname__
        metadata._ihv_incomplete_import_metadata_patch = True
        module.TaskViewSet.metadata = metadata


class _CvatDataMetaPatchFinder(importlib.abc.MetaPathFinder):
    _target = "cvat.apps.engine.views"

    def find_spec(self, fullname, path=None, target=None):
        if fullname != self._target:
            return None

        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec and spec.loader:
            spec.loader = _CvatDataMetaPatchLoader(spec.loader)
        return spec


sys.meta_path.insert(0, _CvatDataMetaPatchFinder())
