"""Validation utilities and Pydantic models for Scrapy YAML configuration files, including filter, listings, pagination, navigation, and meta config schemas."""
import os
import re
from typing import Dict, List, Optional, Union

import yaml
from poc.logging_config import generic_logger
from pydantic import (BaseModel, Field, field_validator,
                      model_validator)


def is_selector(value: str) -> bool:
    """
    Check if a string is a selector expression (xpath, css, or regex).

    Args:
        value (str): The value to check.

    Returns:
        bool: True if the value is a selector expression, False otherwise.
    """
    return isinstance(value, str) and (value.strip().startswith("xpath(") or value.strip().startswith("css(") or value.strip().startswith("regex("))


def load_and_validate_base_config(path: str) -> 'ScrapyConfig':
    """
    Load and validate the base YAML config file using Pydantic.

    Args:
        path (str): Path to the YAML config file.

    Returns:
        ScrapyConfig: The validated ScrapyConfig object.
    """
    with open(path, "r", encoding="utf-8") as f:
        config_dict = yaml.safe_load(f)
    return ScrapyConfig(**config_dict)


def load_and_validate_meta_config(meta_path: str) -> 'MetaConfig':
    """
    Load and validate the meta YAML config file using Pydantic.

    Args:
        meta_path (str): Path to the meta YAML config file.

    Returns:
        MetaConfig: The validated MetaConfig object.
    """
    with open(meta_path, "r", encoding="utf-8") as f:
        import yaml
        raw_meta = yaml.safe_load(f)
    return MetaConfig(**raw_meta)


def validate_config(path: str) -> None:
    """
    Pre-flight Pydantic validation of base + optional meta config.
    Raises ValidationError (or other) on failure.

    Args:
        path (str): Path to the YAML config file.

    Returns:
        None
    """
    load_and_validate_base_config(path)
    meta_path = path.replace(".yaml", "_meta.yaml")
    if os.path.exists(meta_path):
        load_and_validate_meta_config(meta_path)
    generic_logger.info("Config at %s passed validation", path)

# ----- Filter Block -----


class FilterAttributes(BaseModel):
    filter_values_path: str
    filter_values_link: str
    filter_group_path: Optional[str] = None

    @field_validator("*")
    def validate_selector(cls, v):
        if v and not is_selector(v):
            raise ValueError(
                "Must be a selector expression (xpath(...) or css(...) or regex(...))")
        return v


class FilterSection(BaseModel):
    filter_name: Optional[str]
    filter_values: Optional[List[str]] = None

    @model_validator(mode="after")
    def check_filter_name_required(self):
        if self.filter_values and not self.filter_name:
            raise ValueError(
                "If 'filter_values' is given, 'filter_name' is required.")
        return self


class Filters(BaseModel):
    anchor_href: bool
    pagination: bool
    container_path: str
    attributes: FilterAttributes
    filter_section: Optional[List[FilterSection]]

    @field_validator("container_path")
    def validate_container_path(cls, v):
        if not is_selector(v):
            raise ValueError("container_path must be a valid selector")
        return v


# ----- Listings Block -----
class ListingsBlock(BaseModel):
    container: str

    @field_validator("container")
    def validate_container(cls, v):
        if not is_selector(v):
            raise ValueError(
                "Must be xpath(...) or css(...) or regex(...) expression")
        return v


class Listings(BaseModel):
    block: ListingsBlock
    attributes: Dict[str, str]
    apply_filters: bool


# ----- Pagination Block -----
class Pagination(BaseModel):
    enabled: bool
    next_page: Optional[str] = None
    limit_next_page: Optional[Union[int, None]] = None

    @field_validator("next_page")
    def validate_next_page(cls, v, info):
        if info.data.get("enabled") and not v:
            raise ValueError(
                "next_page is required when pagination is enabled")
        if v and not is_selector(v):
            raise ValueError("next_page must be a valid selector")
        return v


# ----- Navigation Block -----
class Block(BaseModel):
    container: str
    attributes: Dict[str, str]
    attribute_to_match: Optional[str]
    include: Optional[List[str]]
    next_level_url: str
    include_fields_in_final_output: Optional[List[str]]

    @field_validator("container", "next_level_url")
    def validate_selector(cls, v):
        if not is_selector(v):
            raise ValueError("Must be a valid selector expression")
        return v

    @model_validator(mode="after")
    def check_include_required(cls, model):
        if model.attribute_to_match and not model.include:
            raise ValueError(
                "If attribute_to_match is set, include must be provided.")
        return model


# ----- Level Block -----
class Level(BaseModel):
    headers: Dict
    block: Optional[Block] = None
    pagination: Pagination


# ----- Base Config -----
class ScrapyConfig(BaseModel):
    start_urls: List[str]
    default_headers: Dict[str, str] = Field(default_factory=dict)
    filters: Optional[Filters] = None
    listings: Listings
    levels: Dict[str, Level]

    @model_validator(mode="before")
    def extract_levels(cls, values):
        levels = {}
        for k in list(values.keys()):
            if re.match(r"level_\d+", k):
                levels[k] = values.pop(k)
        values["levels"] = levels
        return values

    @model_validator(mode="after")
    def require_filters_if_enabled(self):
        if self.listings.apply_filters and not self.filters:
            raise ValueError(
                "filters block is required when apply_filters is true.")
        return self

# ----- Meta Config -----


class MetaConfig(BaseModel):
    key_fields: List[str]
    key_hash: str
    data_store_format: Optional[str]
    fields_to_export: Optional[List[str]] = None
