extends SceneTree

var failed = false
func _initialize():
    call_deferred("check")

func check():
    for id in ["static","blender_copy","blender_rig","bob_static","bob_blender_rig","bob_bind","geo_rig"]:
        if not check_one(id):
            print("FAIL ",id)
            failed = true
    print("ENGINE_FAIL" if failed else "ENGINE_OK")
    quit(1 if failed else 0)

func check_one(id):
    var scene=load("res://"+id+".glb")
    if scene==null: return false
    var n=scene.instantiate()
    root.add_child(n)
    var mesh=n.find_children("*","MeshInstance3D",true,false)
    var sk=n.find_children("*","Skeleton3D",true,false)
    var players=n.find_children("*","AnimationPlayer",true,false)
    if mesh.size()!=1 or mesh[0].mesh==null: return false
    var mat=mesh[0].get_active_material(0)
    var textured=(mat is BaseMaterial3D) and mat.albedo_texture!=null
    var animated=id in ["blender_rig","geo_rig","bob_bind"]
    var ok=textured==(not id.begins_with("bob"))
    print(id," textured=",textured," skeletons=",sk.size()," players=",players.size())
    if animated:
        if sk.is_empty() or players.is_empty() or mesh[0].skin==null: return false
        var ap=players[0]
        var s=sk[0]
        var j=s.find_bone("tip")
        var clip="clip" if id=="bob_bind" else "bend"
        print("  joints=",s.get_bone_count()," binds=",mesh[0].skin.get_bind_count()," clips=",ap.get_animation_list())
        if j<0 or not ap.has_animation(clip): return false
        ap.play(clip)
        ap.seek(0.0,true)
        var q=s.get_bone_pose_rotation(j)
        ap.seek(0.5,true)
        var diff=rad_to_deg(q.angle_to(s.get_bone_pose_rotation(j)))
        print("  duration=",ap.get_animation(clip).length," tip_delta_deg=",diff)
        ok=ok and abs(diff-35)<0.5 and abs(ap.get_animation(clip).length-1.0)<0.001
    else:
        ok=ok and sk.is_empty() and players.is_empty()
    n.free()
    return ok
