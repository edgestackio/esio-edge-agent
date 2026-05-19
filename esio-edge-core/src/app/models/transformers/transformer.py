"""
Base transformer classes for converting ORM entities to API view models.

WHY this file exists:
  The transformer pattern enforces the separation between persistence models
  (entities) and API response models (view models). Without transformers, services
  would either return raw ORM objects (leaking DB structure to clients) or do
  ad-hoc mapping inline (scattering conversion logic across multiple places).

  Transformers also own timezone conversion: all entities store UTC, and
  transformers convert timestamps to the client's timezone before producing
  view models. This makes timezone handling explicit and testable.

CLASS HIERARCHY:
  BaseTransformer          → holds timezone context, converts collections
  RecordTransformer (ABC)  → contract for single-row dict → model conversion
                             (used when reading raw SQL query results)
  RecordCollectionTransformer → adapts RecordTransformer for bulk conversions

ADDING A TRANSFORMER FOR A NEW ENTITY:
  1. Subclass BaseTransformer in models/transformers/entity_transformers.py.
  2. Implement to_model(entity, tzname) to call model_validate() and convert
     any datetime fields using convert_utc_datetime_to_tz().
  3. Register a get_<entity>_transformer() or inject it through get_<entity>_service()
     in app/depends.py.
"""
import abc

from typing import List, Optional
from pydantic import BaseModel

from app.core.helpers.logging_helpers import get_logger
log = get_logger(__name__)


class BaseTransformer:
    """
    Base class for all entity↔view-model transformers.

    Provides both directions of conversion:
      to_model(entity)  — entity (DB, UTC datetimes) → view model (user-TZ datetimes)
      to_entity(model)  — view model (user-TZ datetimes) → entity (UTC datetimes)

    The tzname is set at construction time (from the request timezone) so the same
    transformer instance handles all conversions for a single request consistently.
    """

    def __init__(self, tzname: str = None):
        self.tzname = tzname

    def get_timezone(self, tzname: str = None):
        return tzname if tzname else self.tzname

    # ------------------------------------------------------------------
    # Entity → View model  (DB → API response)
    # ------------------------------------------------------------------

    def to_models(self, entities, tzname: str = None):
        """Convert a collection of entities to view models."""
        models = []
        for entity in entities:
            model = self.to_model(entity, tzname=tzname)
            models.append(model)
        return models

    def to_model(self, entity, tzname=None):
        """Convert a single entity to a view model with UTC→user-TZ datetime conversion.

        Subclasses must override this. Use convert_utc_datetime_to_tz() on all
        datetime fields before returning the view model.
        """
        pass

    # ------------------------------------------------------------------
    # View model → Entity  (API input → DB)
    # ------------------------------------------------------------------

    def to_entities(self, models, tzname: str = None):
        """Convert a collection of view models to entities."""
        return [self.to_entity(model, tzname=tzname) for model in (models or []) if model]

    def to_entity(self, model, tzname=None):
        """Convert a single view model to an entity with user-TZ→UTC datetime conversion.

        Subclasses must override this for any entity type that accepts datetime input
        from the client. Use convert_tz_datetime_to_utc() on all datetime fields
        before returning the entity, so all stored timestamps are in UTC.

        This is the reverse of to_model(). It is called by services when persisting
        data that originated from the client (not from the database).
        """
        pass


class RecordTransformer(abc.ABC):

    @staticmethod
    def map_model_columns(row: Optional[dict], model: BaseModel, column_mapping: dict) -> Optional[BaseModel]:
        if not row:
            return None

        for k, v in column_mapping.items():
            model.__setattr__(k, row.get(v['name'], v['default']))
        return model

    @abc.abstractmethod
    def convert_record(self, row: dict) -> Optional[BaseModel]:
        """
        Convert a single BaseModel model from one row.get('from the SQL database

        Args:
            row: a Record from a SQL database result

        Returns:
            BaseModel model

        """
        pass


class RecordCollectionTransformer(RecordTransformer):

    def convert_record(self, row: Optional[dict]):
        pass

    def convert_records(self, rows: List[dict]):
        """
        Convert multiple BaseModel models from a collection of row.get(' from the SQL database

        Args:
            rows: RecordCollection of SQL database results

        Returns:
            BaseModel model

        """
        collection = []
        for row in rows if rows else []:
            collection.append(self.convert_record(row=row))
        return collection
