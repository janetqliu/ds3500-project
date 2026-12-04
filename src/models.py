from pydantic import BaseModel
from pydantic import BaseModel, Field
from typing import Optional

class HealthResponse(BaseModel):
    status: str
    version: str

class DatasetInfo(BaseModel):
    id: int
    filename: str
    rows: int
    columns: int
    column_names: list[str]

class ValidationSettings(BaseModel):
    required_columns: list[str] = Field(default_factory=list)
    numeric_columns: list[str] = Field(default_factory=list)

class MissingSettings(BaseModel):
    enabled: bool = True
    axis: str = "rows"

class OutlierSettings(BaseModel):
    enabled: bool = False
    columns: list[str] = Field(default_factory=list)
    method: str = 'iqr'
    threshold: float = 1.5

class ProcessingSettings(BaseModel):
    remove_duplicates: bool = True
    missing: MissingSettings = Field(default_factory=MissingSettings)
    outliers: OutlierSettings = Field(default_factory=OutlierSettings)

class ProcessConfig(BaseModel):
    validation: ValidationSettings = Field(default_factory=ValidationSettings)
    processing: ProcessingSettings = Field(default_factory=ProcessingSettings)

class ProcessingReport(BaseModel):
    id: int
    validation_rows_removed: int
    cleaning_report: dict[str, int]

class DuolingoUploadInfo(BaseModel):
    filename: str
    rows: int
    columns: int
    column_names: list[str]

class DuolingoDataResponse(BaseModel):
    data: list[dict]
    total_rows: int

class DuolingoProcessingReport(BaseModel):
    validation_rows_removed: int
    cleaning_report: dict

class DayOfWeekRecall(BaseModel):
    day_of_week: str
    mean_recall: Optional[float]
    n_obs: int

class LanguageDayOfWeekRecall(DayOfWeekRecall):
    learning_language: str

class RecallByDayOfWeekResponse(BaseModel):
    by_language: list[LanguageDayOfWeekRecall]
    overall: list[DayOfWeekRecall]
