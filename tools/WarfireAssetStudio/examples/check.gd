extends SceneTree
func _initialize():
    call_deferred("test")
func test():
    var n=load("res://mannequin_rig.glb").instantiate()
    root.add_child(n)
    var sk=n.find_children("*","Skeleton3D",true,false)[0]
    var mesh=n.find_children("*","MeshInstance3D",true,false)[0]
    var ap=n.find_children("*","AnimationPlayer",true,false)[0]
    print("bones=",sk.get_bone_count()," binds=",mesh.skin.get_bind_count()," clips=",ap.get_animation_list())
    var j=sk.find_bone("forearm.R")
    if j<0: j=sk.find_bone("forearm_R")
    if j<0 or not ap.has_animation("elbow_test") or sk.get_bone_count()!=18 or mesh.skin.get_bind_count()!=18:
        quit(2)
        return
    ap.play("elbow_test")
    ap.seek(0.0,true)
    var q=sk.get_bone_pose_rotation(j)
    ap.seek(0.5,true)
    var diff=rad_to_deg(q.angle_to(sk.get_bone_pose_rotation(j)))
    print("right_forearm_delta_deg=",diff)
    if abs(diff-65)>.5: quit(3)
    else:
        print("MANNEQUIN_OK")
        quit(0)
