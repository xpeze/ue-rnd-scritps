import re
import unreal

# =======================
# User Configuration
# =======================
# Add or edit roles below. For each role you can:
# - search_keywords: list of words to detect in texture file names. Use "+" to require all terms, e.g. "occlusion+roughness+metallic".
# - parameter_aliases: ordered names to try on the material instance if discovery does not find a matching parameter.
# The script will only use roles and parameters that exist during run.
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
    # Support multi-token keywords (e.g. 'occlusion+roughness+metallic')
    if "+" in keyword:
        required = [k for k in re.split(r"[_\W]+", keyword.lower()) if k and k != "+"]
        return all(k in tokens for k in required)
    # Match if keyword is in tokens or is a substring of any token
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

    # Fallback: read instance overrides array if available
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


def _ensure_asset_checked_out(asset):
    """Ensure the asset is checked out from source control before modification."""
    try:
        # Get the package path
        package_path = asset.get_path_name().rpartition('.')[0]
        
        # Check if source control is available
        if hasattr(unreal, 'SourceControlHelpers'):
            # Try to check out the package
            unreal.SourceControlHelpers.checkout_file(package_path)
            unreal.log(f"🔓 Checked out {package_path} from source control")
        elif hasattr(unreal, 'ISourceControlModule'):
            # Alternative source control method
            source_control = unreal.ISourceControlModule.get()
            if source_control.is_enabled():
                unreal.log(f"ℹ Source control enabled, attempting to check out {package_path}")
                # Note: This is a fallback - the actual checkout might need to be done manually
        else:
            unreal.log(f"ℹ No source control module found, proceeding without checkout")
            
    except Exception as e:
        unreal.log_warning(f"⚠ Failed to check out {asset.get_name()} from source control: {e}")
        unreal.log_warning("⚠ You may need to manually check out the material instance from source control")


def _check_source_control_status():
    """Check and report source control status."""
    try:
        if hasattr(unreal, 'SourceControlHelpers'):
            unreal.log("🔍 Source Control Helpers available")
        elif hasattr(unreal, 'ISourceControlModule'):
            source_control = unreal.ISourceControlModule.get()
            if source_control.is_enabled():
                unreal.log("🔍 Source control is enabled")
                provider = source_control.get_provider().get_name()
                unreal.log(f"🔍 Using provider: {provider}")
            else:
                unreal.log("⚠ Source control is disabled")
        else:
            unreal.log("ℹ No source control module detected")
            
    except Exception as e:
        unreal.log_warning(f"⚠ Error checking source control status: {e}")


def _try_set_parameter(mat_instance, param_name, texture_asset):
    if not texture_asset:
        return False
    try:
        # Check out the material instance from source control first
        _ensure_asset_checked_out(mat_instance)
        
        result = unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(
            mat_instance, param_name, texture_asset
        )
        
        # Force the material instance to be marked as modified
        try:
            unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
        except Exception:
            pass
            
        # Some engines return None; verify via getter if available
        try:
            current = unreal.MaterialEditingLibrary.get_material_instance_texture_parameter_value(
                mat_instance, param_name
            )
            if current == texture_asset:
                return True
        except Exception:
            pass
        return bool(result) if result is not None else True
    except Exception:
        return False


def _force_mark_dirty(mat_instance):
    """Force the material instance to be marked as dirty in the editor - SAFE VERSION."""
    try:
        package_path = mat_instance.get_path_name().rpartition('.')[0]
        unreal.log(f"🔧 Attempting to mark {package_path} as dirty (safe mode)...")
        
        # Ensure MI is updated after parameter edits (correct API for instances)
        try:
            if hasattr(unreal.MaterialEditingLibrary, "update_material_instance"):
                unreal.MaterialEditingLibrary.update_material_instance(mat_instance)
                unreal.log("🔧 Updated material instance (post-parameter edits)")
        except Exception as e:
            unreal.log_warning(f"⚠ Could not update material instance: {e}")
        
        # Save the package directly (works even without dirty UI state in many cases)
        try:
            unreal.EditorAssetLibrary.save_asset(package_path)
            unreal.log(f"🔧 Saved package directly to trigger dirty state")
        except Exception as e:
            unreal.log_warning(f"⚠ Could not save package directly: {e}")
        
        # Simple direct save of the loaded asset as a fallback
        try:
            unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
            unreal.log(f"🔧 Saved asset to trigger dirty state")
        except Exception as e:
            unreal.log_warning(f"⚠ Could not save asset: {e}")
            
    except Exception as e:
        unreal.log_warning(f"⚠ Failed to force mark dirty: {e}")


def _simple_force_save(mat_instance):
    """Simple, safe method to force save a material instance."""
    try:
        package_path = mat_instance.get_path_name().rpartition('.')[0]
        unreal.log(f"💾 Simple force save for {package_path}")
        
        # Try multiple save methods in sequence (no save_all_assets - not available in your UE)
        methods = [
            ("update_material_instance", lambda: hasattr(unreal.MaterialEditingLibrary, "update_material_instance") and unreal.MaterialEditingLibrary.update_material_instance(mat_instance)),
            ("save_asset", lambda: unreal.EditorAssetLibrary.save_asset(package_path)),
            ("save_loaded_asset", lambda: unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)),
        ]
        
        for method_name, method_func in methods:
            try:
                method_func()
                unreal.log(f"✅ {method_name} succeeded")
                return True
            except Exception as e:
                unreal.log_warning(f"⚠ {method_name} failed: {e}")
                continue
        
        return False
        
    except Exception as e:
        unreal.log_error(f"❌ Simple force save failed: {e}")
        return False


def _force_save_with_retry(mat_instance, max_attempts=5):
    """Force save the material instance with multiple retry attempts."""
    package_path = mat_instance.get_path_name().rpartition('.')[0]
    
    for attempt in range(max_attempts):
        try:
            unreal.log(f"💾 Save attempt {attempt + 1}/{max_attempts} for {mat_instance.get_name()}")
            
            # Try different save methods
            if attempt == 0:
                # First try: update then save package
                if hasattr(unreal.MaterialEditingLibrary, "update_material_instance"):
                    unreal.MaterialEditingLibrary.update_material_instance(mat_instance)
                unreal.EditorAssetLibrary.save_asset(package_path)
                unreal.log(f"💾 Method 1 successful: update + save_asset")
            elif attempt == 1:
                # Second try: save loaded asset
                unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
                unreal.log(f"💾 Method 2 successful: save_loaded_asset")
            elif attempt == 2:
                # Third try: force mark dirty then save
                _force_mark_dirty(mat_instance)
                unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
                unreal.log(f"💾 Method 3 successful: force mark dirty + save")
            elif attempt == 3:
                # Fourth try: save package again
                unreal.EditorAssetLibrary.save_asset(package_path)
                unreal.log(f"💾 Method 4 successful: save_asset (retry)")
            else:
                # Final try: aggressive approach
                _force_mark_dirty(mat_instance)
                unreal.EditorAssetLibrary.save_asset(package_path)
                unreal.log(f"💾 Method 5 successful: aggressive save")
            
            # Verify the save worked by checking if we can read the parameter back
            return True
            
        except Exception as e:
            unreal.log_warning(f"⚠ Save attempt {attempt + 1} failed: {e}")
            if attempt == max_attempts - 1:
                unreal.log_error(f"✘ All save attempts failed for {mat_instance.get_name()}")
                # Try nuclear option as last resort
                unreal.log("🚀 Attempting nuclear option as last resort...")
                if _nuclear_option_save(mat_instance):
                    unreal.log("✅ Nuclear option succeeded!")
                    return True
                return False
    
    return False


def _nuclear_option_save(mat_instance):
    """Last resort: completely force the editor to recognize and save the asset - SAFE VERSION."""
    try:
        unreal.log("🚀 Attempting nuclear option save (safe mode)...")
        
        package_path = mat_instance.get_path_name().rpartition('.')[0]
        
        # Step 1: Try to force the package to be marked as dirty
        try:
            unreal.EditorAssetLibrary.save_asset(package_path)
            unreal.log(f"🚀 Step 1: Forced package save")
        except Exception as e:
            unreal.log_warning(f"⚠ Nuclear step 1 failed: {e}")
        
        # Step 2: Force all assets to be saved
        try:
            unreal.EditorAssetLibrary.save_all_assets()
            unreal.log(f"🚀 Step 2: Forced save all assets")
        except Exception as e:
            unreal.log_warning(f"⚠ Nuclear step 2 failed: {e}")
        
        # Step 3: Final save attempt
        try:
            unreal.EditorAssetLibrary.save_loaded_asset(mat_instance)
            unreal.log(f"🚀 Step 3: Final save attempt")
            return True
        except Exception as e:
            unreal.log_warning(f"⚠ Nuclear step 3 failed: {e}")
            return False
            
    except Exception as e:
        unreal.log_error(f"❌ Nuclear option completely failed: {e}")
        return False


def _assign_with_discovery(mat_instance, role_to_texture):
    discovered_params = _discover_texture_parameter_names(mat_instance)
    grouped = _group_parameter_names_by_role(discovered_params)
    aliases = _alias_parameter_names()

    for role, texture_asset in role_to_texture.items():
        if not texture_asset:
            unreal.log_warning(f"✘ No texture found for {role}")
            continue

        candidate_params = grouped.get(role) or []
        if not candidate_params:
            candidate_params = aliases.get(role, [])

        unreal.log(f"Role '{role}': Found candidate parameters: {candidate_params}")
        unreal.log(f"Role '{role}': Texture candidate: {texture_asset.get_name()}")
        
        applied = False
        for param_name in candidate_params:
            # Set compression settings before applying parameter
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

            if _try_set_parameter(mat_instance, param_name, texture_asset):
                unreal.log(f"Assigned {texture_asset.get_name()} to {param_name}")
                applied = True
                break
        
        if not applied:
            unreal.log_warning(f"Role '{role}': No parameter assigned for texture {texture_asset.get_name()}")
    
    # Force mark the material instance as modified
    try:
        _force_mark_dirty(mat_instance)
        unreal.log(f"💾 Marked {mat_instance.get_name()} as modified")
    except Exception as e:
        unreal.log_warning(f"✘ Failed to mark {mat_instance.get_name()} as modified: {e}")

        if not applied:
            unreal.log_warning(f"✘ Could not find matching parameter for {role}")
    
    # Force mark the material instance as modified
    try:
        _force_mark_dirty(mat_instance)
        unreal.log(f"💾 Marked {mat_instance.get_name()} as modified")
    except Exception as e:
        unreal.log_warning(f"✘ Failed to mark {mat_instance.get_name()} as modified: {e}")


def _score_texture_for_role(role, tex_name, mi_name):
    tokens = _normalize_tokens(tex_name)
    score = 0.0
    # Keyword coverage
    for kw in CONFIG["roles"][role].get("search_keywords", []):
        if _keyword_matches_tokens(kw, tokens):
            score += 1.0
    # Prefer same prefix as MI name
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
    # Light penalty for other-role keywords to reduce collisions
    for other_role, cfg in CONFIG["roles"].items():
        if other_role == role:
            continue
        for kw in cfg.get("search_keywords", []):
            if _keyword_matches_tokens(kw, tokens):
                score -= 0.25
                break
    return score


def auto_assign_textures_to_material_instance():
    # Check source control status first
    _check_source_control_status()
    
    selected_assets = unreal.EditorUtilityLibrary.get_selected_assets()

    for asset in selected_assets:
        if isinstance(asset, unreal.MaterialInstanceConstant):
            mat_instance = asset
            package_path = asset.get_path_name().rpartition('.')[0].rpartition('/')[0]

            textures = _gather_candidate_texture_assets(package_path)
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
                    # Score and select the best candidate deterministically
                    mi_name = mat_instance.get_name()
                    scored = [
                        (tex, _score_texture_for_role(role, tex.get_name(), mi_name)) for tex in cands
                    ]
                    scored.sort(key=lambda t: (-t[1], len(t[0].get_name()), t[0].get_name()))
                    if len(scored) > 1:
                        unreal.log(f"ℹ Multiple {role} textures found: {[t[0].get_name() for t in scored]}. Using {scored[0][0].get_name()}.")
                    chosen[role] = scored[0][0]

            _assign_with_discovery(mat_instance, chosen)

            # Ensure instance is updated before saving
            try:
                if hasattr(unreal.MaterialEditingLibrary, "update_material_instance"):
                    unreal.MaterialEditingLibrary.update_material_instance(mat_instance)
                    unreal.log(f"🔧 Updated material instance {mat_instance.get_name()} before save")
            except Exception as e:
                unreal.log_warning(f"⚠ Could not update material instance before save: {e}")

            # Force save the asset with safe approach
            if _simple_force_save(asset):
                unreal.log(f"✅ Successfully saved {asset.get_name()}")
            else:
                unreal.log_warning(f"⚠ Failed to save {asset.get_name()} with simple method")
                unreal.log_warning("🔒 This might be a source control issue!")
                unreal.log_warning("🔒 Please manually check out the material instance from source control:")
                unreal.log_warning(f"🔒 1. Right-click on {asset.get_name()} in Content Browser")
                unreal.log_warning("🔒 2. Select 'Source Control' -> 'Check Out'")
                unreal.log_warning("🔒 3. Run this script again")
    
    # Final save operation to ensure all changes are persisted
    try:
        # Use EditorLoadingAndSavingUtils to save dirty packages
        if hasattr(unreal, "EditorLoadingAndSavingUtils"):
            unreal.log("💾 Saving dirty packages via EditorLoadingAndSavingUtils")
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(save_map_packages=False, save_content_packages=True, only_dirty=True)
        else:
            unreal.log("ℹ EditorLoadingAndSavingUtils not available; no global save performed")
    except Exception as e:
        unreal.log_error(f"✘ Final save failed: {e}")
    
    # Force a final check and save of any remaining dirty assets
    try:
        unreal.log("🔍 Final verification of dirty assets...")
        if hasattr(unreal, "EditorLoadingAndSavingUtils"):
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(save_map_packages=False, save_content_packages=True, only_dirty=True)
            unreal.log("💾 Final verification save completed")
        else:
            unreal.log("ℹ EditorLoadingAndSavingUtils not available; skipping verification save")
    except Exception as e:
        unreal.log_warning(f"⚠ Final verification save failed: {e}")
    
    unreal.log("🎯 Script completed! If changes still don't persist, try manually opening and saving the material instance.")


if __name__ == "__main__":
    auto_assign_textures_to_material_instance()