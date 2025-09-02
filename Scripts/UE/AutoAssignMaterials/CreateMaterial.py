import unreal
import re

# =======================
# User Configuration (copied from AutoAssignMaterial.py)
# =======================
MASTER_MATERIAL_PATH = "/Game/HT/QA_PBR"  # Change to your master material path
MATERIAL_INSTANCE_PREFIX = "MI_"  # Prefix for new material instances

CONFIG = {
    "roles": {
        "base": {
            "search_keywords": [
                "basecolor", "albedo", "base", "color", "diffuse", "bc", "diff",
                "_col", "_color_", "_diffuse_", "_base_", "_albedo_"
            ],
            "parameter_aliases": ["BaseColor", "Base", "Albedo", "Color", "Diffuse", "DiffuseColor"],
        },
        "orm": {
            "search_keywords": [
                "orm", "rma", "arm", "mra", "occlusionroughnessmetallic", "occlusion+roughness+metallic",
            ],
            "parameter_aliases": ["ORM", "OcclusionRoughnessMetallic", "Occlusion_Roughness_Metallic"],
        },
        "normal": {
            "search_keywords": [
                "normal", "nrm", "norm", "_n", "nor", "normaldx", "nor_dx", 
                "nrm_dx", "_nor_dx_", "_nor_", "_nrm_", "normals", "_normal_"
            ],
            "parameter_aliases": ["Normal", "NormalMap", "N", "normalMap"],
        },
        "roughness": {
            "search_keywords": ["roughness", "rough", "_rough_", "gls", "gloss", "glossiness", "_rgh_"],
            "parameter_aliases": ["Roughness", "RoughnessMap", "Rough"],
        },
        "metallic": {
            "search_keywords": ["metallic", "metal", "_mtl_", "metalness", "_metal_", "mtl"],
            "parameter_aliases": ["Metallic", "MetallicMap", "Metal"],
        },
        "ao": {
            "search_keywords": [
                "ao", "occlusion", "ambientocclusion", "ambient_occlusion",
                "_ao_", "occ", "_occlusion_", "ambient"
            ],
            "parameter_aliases": ["AmbientOcclusion", "AO", "Occlusion", "AmbientOcclusionMap"],
        },
        "emissive": {
            "search_keywords": ["emissive", "emissivecolor", "emi"],
            "parameter_aliases": ["Emissive", "EmissiveColor", "Emissive_Color"],
        },
        "height": {
            "search_keywords": [
                "height", "displacement", "disp", "parallax", 
                "_h_", "_height_", "_disp_", "bump", "_bump_", "heightmap"
            ],
            "parameter_aliases": ["Height", "Displacement", "Parallax", "HeightMap", "DisplacementMap"],
        },
        "specular": {
            "search_keywords": ["specular", "spec"],
            "parameter_aliases": ["Specular"],
        },
        "fuzz": {
            "search_keywords": ["fuzz", "fuzzy"],
            "parameter_aliases": ["Fuzz"],
        },
    },
    "search": {
        "textures_subfolder_name": "Textures",
        "search_textures_subfolder_first": True,
        "recursive_in_subfolder": True,
        "fallback_to_material_folder": True,
        "recursive_in_fallback": False,
    },
    "selection_policy": {
        "prefer_material_prefix": True,
        "fallback": "best_match",  # options: "best_match", "first"
    },
}

def _normalize_tokens(text):
    # First get individual tokens
    tokens = [t for t in re.split(r"[_\W]+", text.lower()) if t]
    # Then get combined tokens from underscore splits
    parts = text.lower().split('_')
    if len(parts) > 1:
        # Add last two parts
        tokens.append(parts[-1])
        tokens.append(parts[-2])
        # Add combined parts for multi-part patterns
        for i in range(len(parts)-1):
            tokens.append(parts[i] + '_' + parts[i+1])
    # Add the full lowercase string for exact matching
    tokens.append(text.lower())
    return set(tokens)

def _keyword_matches_tokens(keyword, tokens):
    if "+" in keyword:
        required = [k for k in re.split(r"[_\W]+", keyword.lower()) if k and k != "+"]
        return all(k in tokens for k in required)
    kw = keyword.lower()
    if kw in tokens:
        return True
    for t in tokens:
        if kw in t:
            return True
    return False

def _match_roles_for_name(asset_name):
    tokens = _normalize_tokens(asset_name)
    matches = []
    for role, cfg in CONFIG["roles"].items():
        for kw in cfg.get("search_keywords", []):
            if _keyword_matches_tokens(kw, tokens):
                matches.append(role)
                break
    return matches

def _gather_candidate_texture_assets(package_path):
    candidates = []
    textures_subfolder_name = CONFIG["search"]["textures_subfolder_name"]
    texture_folder = f"{package_path}/{textures_subfolder_name}"

    search_plan = []
    if CONFIG["search"]["search_textures_subfolder_first"]:
        search_plan.append((texture_folder, CONFIG["search"]["recursive_in_subfolder"]))
    if CONFIG["search"]["fallback_to_material_folder"]:
        search_plan.append((package_path, CONFIG["search"]["recursive_in_fallback"]))

    for folder, recursive in search_plan:
        if unreal.EditorAssetLibrary.does_directory_exist(folder):
            paths = unreal.EditorAssetLibrary.list_assets(folder, recursive=recursive, include_folder=False)
            candidates.extend(paths)

    unique_paths = list(dict.fromkeys(candidates))
    textures = []
    for path in unique_paths:
        asset = unreal.EditorAssetLibrary.load_asset(path)
        if isinstance(asset, unreal.Texture) or isinstance(asset, unreal.Texture2D):
            textures.append(asset)
    return textures

def _find_role_textures(textures, mi_name):
    role_candidates = {role: [] for role in CONFIG["roles"].keys()}
    for tex in textures:
        tex_name = tex.get_name()
        matched_roles = _match_roles_for_name(tex_name)
        for role in matched_roles:
            role_candidates[role].append(tex)
    chosen = {}
    for role, cands in role_candidates.items():
        if not cands:
            chosen[role] = None
            continue
        if len(cands) == 1 or CONFIG["selection_policy"].get("fallback") == "first":
            chosen[role] = cands[0]
        else:
            scored = [
                (tex, _score_texture_for_role(role, tex.get_name(), mi_name)) for tex in cands
            ]
            scored.sort(key=lambda t: (-t[1], len(t[0].get_name()), t[0].get_name()))
            chosen[role] = scored[0][0]
    return chosen

def _score_texture_for_role(role, tex_name, mi_name):
    tokens = _normalize_tokens(tex_name)
    score = 0.0
    for kw in CONFIG["roles"][role].get("search_keywords", []):
        if _keyword_matches_tokens(kw, tokens):
            score += 1.0
    if CONFIG["selection_policy"].get("prefer_material_prefix", True):
        a = mi_name.lower()
        b = tex_name.lower()
        common = 0
        for ca, cb in zip(a, b):
            if ca == cb:
                common += 1
            else:
                break
        score += min(common / max(len(a), 1), 1.0) * 2.0
    for other_role, cfg in CONFIG["roles"].items():
        if other_role == role:
            continue
        for kw in cfg.get("search_keywords", []):
            if _keyword_matches_tokens(kw, tokens):
                score -= 0.25
                break
    return score

def _discover_texture_parameter_names(mat_instance):
    discovered = set()
    try:
        names = unreal.MaterialEditingLibrary.get_texture_parameter_names(mat_instance)
        for n in names:
            discovered.add(str(n))
    except Exception:
        pass
    try:
        parent = mat_instance.get_editor_property("parent")
        if parent:
            parent_names = unreal.MaterialEditingLibrary.get_texture_parameter_names(parent)
            for n in parent_names:
                discovered.add(str(n))
    except Exception:
        pass
    try:
        for tpv in mat_instance.get_editor_property("texture_parameter_values"):
            info = getattr(tpv, "parameter_info", None)
            name = getattr(info, "name", None)
            if name:
                discovered.add(str(name))
    except Exception:
        pass
    return list(discovered)

def _group_parameter_names_by_role(param_names):
    role_to_params = {role: [] for role in CONFIG["roles"].keys()}
    for raw_name in param_names:
        name = str(raw_name)
        tokens = _normalize_tokens(name)
        for role, cfg in CONFIG["roles"].items():
            matched = False
            # First try exact matches with parameter aliases
            for alias in cfg.get("parameter_aliases", []):
                if alias.lower() == name.lower():
                    role_to_params[role].insert(0, name)  # Prioritize exact matches
                    matched = True
                    break
            if not matched:
                # Then try partial matches
                for alias in cfg.get("parameter_aliases", []):
                    if _keyword_matches_tokens(alias, tokens):
                        role_to_params[role].append(name)
                        break
    return role_to_params

def _alias_parameter_names():
    return {role: cfg.get("parameter_aliases", []) for role, cfg in CONFIG["roles"].items()}

def _set_ideal_compression(texture_asset, role):
    if not texture_asset:
        return
    try:
        if role in ["ao", "roughness", "height", "orm", "metallic", "specular", "fuzz"]:
            texture_asset.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            texture_asset.set_editor_property("sRGB", False)
        elif role == "base":
            texture_asset.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
            texture_asset.set_editor_property("sRGB", True)
        elif role == "normal":
            texture_asset.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            texture_asset.set_editor_property("sRGB", False)
        else:
            texture_asset.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
        unreal.EditorAssetLibrary.save_loaded_asset(texture_asset)
        unreal.log(f"Set ideal compression for {texture_asset.get_name()} as {role}")
    except Exception as e:
        unreal.log_warning(f"Failed to set compression for {texture_asset.get_name()}: {e}")

def _try_set_parameter(mat_instance, param_name, texture_asset, role=None):
    if not texture_asset:
        return False
    if role:
        _set_ideal_compression(texture_asset, role)
    try:
        result = unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
            mat_instance, param_name, texture_asset
        )
        unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
        return True
    except Exception:
        return False


def create_material_instance_with_textures():
    selected_assets = unreal.EditorUtilityLibrary.get_selected_assets()
    if not selected_assets:
        unreal.log_warning("No asset selected.")
        return
    selected_texture = None
    for asset in selected_assets:
        if isinstance(asset, unreal.Texture) or isinstance(asset, unreal.Texture2D):
            selected_texture = asset
            break
    if not selected_texture:
        unreal.log_warning("Please select a texture.")
        return
    # Gather candidate textures using AutoAssignMaterial.py logic
    package_path = selected_texture.get_path_name().rpartition('/')[0]
    textures = _gather_candidate_texture_assets(package_path)
    
    # Extract base name without texture type indicators
    texture_name = selected_texture.get_name()
    name_parts = texture_name.split('_')
    base_name = []
    for part in name_parts:
        # Stop when we hit a known texture type indicator
        lower_part = part.lower()
        if any(kw in lower_part for role in CONFIG["roles"].values() 
               for kw in role["search_keywords"]):
            break
        base_name.append(part)
    
    mi_name = MATERIAL_INSTANCE_PREFIX + "_".join(base_name)
    mi_path = f"{package_path}/{mi_name}"
    master_material = unreal.EditorAssetLibrary.load_asset(MASTER_MATERIAL_PATH)
    if not master_material:
        unreal.log_error(f"Master material not found: {MASTER_MATERIAL_PATH}")
        return
    # Check if MI already exists
    existing_mi = unreal.EditorAssetLibrary.load_asset(mi_path)
    if existing_mi and isinstance(existing_mi, unreal.MaterialInstanceConstant):
        mat_instance = existing_mi
        unreal.log(f"Material instance already exists: {mi_path}. Updating texture slots only.")
    else:
        mat_instance = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            asset_name=mi_name,
            package_path=package_path,
            asset_class=unreal.MaterialInstanceConstant,
            factory=unreal.MaterialInstanceConstantFactoryNew()
        )
        mat_instance.set_editor_property("parent", master_material)
        unreal.log(f"Created new material instance: {mi_path}")
    # Find role textures using scoring
    role_textures = _find_role_textures(textures, mi_name)
    # Assign textures
    param_names = _discover_texture_parameter_names(mat_instance)
    grouped = _group_parameter_names_by_role(param_names)
    aliases = _alias_parameter_names()
    for role, texture_asset in role_textures.items():
        if not texture_asset:
            continue
        candidate_params = grouped.get(role) or []
        if not candidate_params:
            candidate_params = aliases.get(role, [])
        unreal.log(f"Role '{role}': Found candidate parameters: {candidate_params}")
        unreal.log(f"Role '{role}': Texture candidate: {texture_asset.get_name()}")
        assigned = False
        for param_name in candidate_params:
            if _try_set_parameter(mat_instance, param_name, texture_asset, role=role):
                unreal.log(f"Assigned {texture_asset.get_name()} to {param_name}")
                assigned = True
                break
        if not assigned:
            unreal.log_warning(f"Role '{role}': No parameter assigned for texture {texture_asset.get_name()}")
    unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
    unreal.log(f"Material instance processed: {mi_path}")

if __name__ == "__main__":
    create_material_instance_with_textures()
